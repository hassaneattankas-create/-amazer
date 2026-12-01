"""Rapport mensuel d'un programme partenaire (ex. FONAP) : rattachement des vendeurs et chiffres du mois."""

from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session

from app.database import Base
from app.models.order import Order, OrderFulfillment
from app.models.product import Price
from app.models.restaurant import RestaurantOrder
from app.models.seller_profile import SellerProfile
from app.models.storefront_stat import StorefrontDailyStat
from app.models.user import User
from app.models.vendor import Vendor
from app.routes import admin_program as route


@compiles(JSONB, "sqlite")
def _jsonb_on_sqlite(_type, _compiler, **_kw) -> str:
    return "JSON"


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    # Table produits non créée : ses index PostgreSQL ne passent pas sous SQLite (clé étrangère non vérifiée).
    tables = [User, Vendor, SellerProfile, Price, Order, OrderFulfillment, RestaurantOrder, StorefrontDailyStat]
    Base.metadata.create_all(engine, tables=[t.__table__ for t in tables])
    with Session(engine) as session:
        yield session


def seller(db: Session, uid: str, activity: str = "shop") -> SellerProfile:
    now = datetime.now(UTC)
    db.add(User(id=uid, email=f"{uid}@test.ne", full_name=uid, hashed_password="x", is_active=True))
    db.add(Vendor(id=f"v-{uid}", name=uid, slug=f"slug-{uid}", is_active=True))
    profile = SellerProfile(
        user_id=uid, vendor_id=f"v-{uid}", business_name=f"Boutique {uid}", city="Niamey",
        activity_type=activity, onboarding_fee_paid_at=now - timedelta(days=60),
    )
    db.add(profile)
    db.commit()
    return profile


def test_tag_report_counts_month_activity(db: Session, monkeypatch) -> None:
    monkeypatch.setattr(route, "enforce_csrf", lambda _r: None)
    admin = SimpleNamespace(id="admin")
    shop = seller(db, "awa")
    other = seller(db, "ali")
    route.set_vendor_program(shop.vendor_id, route.ProgramTagUpdate(program_tag=" fonap "), SimpleNamespace(), db, admin)
    assert db.get(SellerProfile, shop.id).program_tag == "FONAP"

    # 6 produits en ligne, 1 masqué.
    for i in range(7):
        db.add(Price(product_id="p1", vendor_id=shop.vendor_id, amount=5000, currency="XOF", is_active=i < 6))
    month_day = date.today().replace(day=1)
    db.add(StorefrontDailyStat(vendor_id=shop.vendor_id, day=month_day, views=40, contacts=3))
    db.add(StorefrontDailyStat(vendor_id=shop.vendor_id, day=month_day - timedelta(days=1), views=99, contacts=9))
    start = datetime.combine(month_day, datetime.min.time(), tzinfo=UTC) + timedelta(hours=10)
    for oid, status in (("o1", "recu"), ("o2", "commande"), ("o3", "annulee")):
        db.add(Order(id=oid, user_id="cliente", status=status, total_amount=10000, created_at=start))
        db.add(OrderFulfillment(order_id=oid, vendor_id=shop.vendor_id, status=status, vendor_amount=9500, commission_amount=500))
    db.commit()

    report = route.program_report("fonap", month_day.strftime("%Y-%m"), db, admin)
    assert report.vendors == 1 and report.rows[0].business_name == "Boutique awa"
    row = report.rows[0]
    assert row.products_online == 6
    assert (row.views, row.contacts) == (40, 3)
    assert (row.orders, row.orders_delivered) == (2, 1)
    assert row.sales_delivered == 10000
    assert row.customers == 1
    assert report.active_shops == 1 and report.vendors_with_order == 1
    assert other.program_tag is None


def test_search_and_invalid_month(db: Session) -> None:
    admin = SimpleNamespace(id="admin")
    seller(db, "zara")
    found = route.search_vendors(db, admin, q="zara")
    assert [v.business_name for v in found] == ["Boutique zara"]
    assert route.search_vendors(db, admin, q="", tag=None) == []
    with pytest.raises(Exception):
        route.program_report("FONAP", "2026-13", db, admin)
