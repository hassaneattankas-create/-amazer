"""Programmes partenaires (ex. FONAP) : rattacher des vendeurs à un programme et produire le rapport du mois.

Le rapport ne lit que des données existantes : produits en ligne, visites et contacts de la vitrine,
commandes boutique et restaurant, ventes livrées. Il sert au suivi des partenariats (rapport mensuel).
"""

from datetime import UTC, date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.csrf import enforce_csrf
from app.core.deps import get_admin_user
from app.database import get_db
from app.core.exceptions import NotFoundError, ValidationDomainError
from app.models.order import Order, OrderFulfillment
from app.models.product import Price
from app.models.restaurant import RestaurantOrder
from app.models.seller_profile import SellerProfile
from app.models.storefront_stat import StorefrontDailyStat
from app.models.user import User
from app.services import shop_plan_service as shop_plan

router = APIRouter(prefix="/admin/programmes", tags=["admin-programmes"])

DELIVERED = ("recu", "CLAIMED")
CANCELLED = ("annulee",)


class ProgramTagUpdate(BaseModel):
    program_tag: str | None = Field(default=None, max_length=40)


class ProgramVendorItem(BaseModel):
    vendor_id: str
    business_name: str
    city: str
    activity_type: str
    program_tag: str | None


class ProgramSummary(BaseModel):
    tag: str
    vendors: int


class ProgramReportRow(BaseModel):
    vendor_id: str
    business_name: str
    city: str
    activity_type: str
    formula: str
    joined_on: str
    products_online: int
    views: int
    contacts: int
    orders: int
    orders_delivered: int
    sales_delivered: float
    customers: int


class ProgramReport(BaseModel):
    tag: str
    month: str
    rows: list[ProgramReportRow]
    vendors: int
    active_shops: int
    products_online: int
    views: int
    contacts: int
    orders: int
    orders_delivered: int
    sales_delivered: float
    vendors_with_order: int


def _clean_tag(tag: str | None) -> str | None:
    value = " ".join((tag or "").split()).upper()
    return value or None


def _month_bounds(month: str) -> tuple[datetime, datetime]:
    try:
        year, mon = (int(part) for part in month.split("-"))
        start = datetime(year, mon, 1, tzinfo=UTC)
    except (ValueError, TypeError) as exc:
        raise ValidationDomainError("Mois invalide (format attendu : AAAA-MM).") from exc
    end = datetime(year + (mon == 12), 1 if mon == 12 else mon + 1, 1, tzinfo=UTC)
    return start, end


def _formula(profile: SellerProfile, now: datetime) -> str:
    if profile.activity_type == "restaurant":
        return "Restaurant (abonnement)"
    if profile.activity_type != "shop":
        return "Premium (abonnement)"
    if shop_plan.is_free_plan(profile, now):
        return "Formule gratuite"
    if profile.subscription_paid_until and profile.subscription_paid_until > now:
        return "Abonnement Boutique"
    return "Essai gratuit"


@router.get("", response_model=list[ProgramSummary])
def list_programs(db: Annotated[Session, Depends(get_db)], _: Annotated[User, Depends(get_admin_user)]) -> list[ProgramSummary]:
    rows = db.execute(
        select(SellerProfile.program_tag, func.count())
        .where(SellerProfile.program_tag.is_not(None))
        .group_by(SellerProfile.program_tag)
        .order_by(SellerProfile.program_tag)
    ).all()
    return [ProgramSummary(tag=tag, vendors=count) for tag, count in rows]


@router.get("/vendors", response_model=list[ProgramVendorItem])
def search_vendors(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_admin_user)],
    q: str = "",
    tag: str | None = None,
) -> list[ProgramVendorItem]:
    """Vendeurs d'un programme (tag) ou recherche par nom / ville pour en ajouter."""
    query = select(SellerProfile)
    clean = _clean_tag(tag)
    if clean:
        query = query.where(SellerProfile.program_tag == clean)
    text = q.strip()
    if text:
        like = f"%{text}%"
        query = query.where(or_(SellerProfile.business_name.ilike(like), SellerProfile.city.ilike(like)))
    elif not clean:
        return []
    profiles = db.scalars(query.order_by(SellerProfile.business_name).limit(200)).all()
    return [
        ProgramVendorItem(
            vendor_id=p.vendor_id,
            business_name=p.business_name,
            city=p.city,
            activity_type=p.activity_type,
            program_tag=p.program_tag,
        )
        for p in profiles
    ]


@router.put("/vendors/{vendor_id}", response_model=ProgramVendorItem)
def set_vendor_program(
    vendor_id: str,
    payload: ProgramTagUpdate,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_admin_user)],
) -> ProgramVendorItem:
    enforce_csrf(request)
    profile = db.scalar(select(SellerProfile).where(SellerProfile.vendor_id == vendor_id))
    if profile is None:
        raise NotFoundError("Vendeur introuvable.")
    profile.program_tag = _clean_tag(payload.program_tag)
    db.commit()
    return ProgramVendorItem(
        vendor_id=profile.vendor_id,
        business_name=profile.business_name,
        city=profile.city,
        activity_type=profile.activity_type,
        program_tag=profile.program_tag,
    )


@router.get("/report", response_model=ProgramReport)
def program_report(
    tag: str,
    month: str,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_admin_user)],
) -> ProgramReport:
    clean = _clean_tag(tag)
    if not clean:
        raise ValidationDomainError("Indiquez le nom du programme.")
    start, end = _month_bounds(month)
    now = datetime.now(UTC)
    profiles = db.scalars(
        select(SellerProfile).where(SellerProfile.program_tag == clean).order_by(SellerProfile.business_name)
    ).all()
    rows: list[ProgramReportRow] = []
    for p in profiles:
        vid = p.vendor_id
        products = db.scalar(select(func.count()).select_from(Price).where(Price.vendor_id == vid, Price.is_active.is_(True))) or 0
        views, contacts = db.execute(
            select(func.coalesce(func.sum(StorefrontDailyStat.views), 0), func.coalesce(func.sum(StorefrontDailyStat.contacts), 0)).where(
                StorefrontDailyStat.vendor_id == vid,
                StorefrontDailyStat.day >= start.date(),
                StorefrontDailyStat.day < end.date(),
            )
        ).one()
        # Commandes boutique : une sous-commande par vendeur.
        shop_base = (
            select(OrderFulfillment, Order)
            .join(Order, Order.id == OrderFulfillment.order_id)
            .where(OrderFulfillment.vendor_id == vid, Order.created_at >= start, Order.created_at < end)
        )
        shop_rows = db.execute(shop_base).all()
        shop_orders = [(f, o) for f, o in shop_rows if o.status not in CANCELLED]
        shop_delivered = [(f, o) for f, o in shop_orders if o.status in DELIVERED or f.status in DELIVERED]
        # Commandes restaurant.
        resto = db.scalars(
            select(RestaurantOrder).where(
                RestaurantOrder.vendor_id == vid,
                RestaurantOrder.created_at >= start,
                RestaurantOrder.created_at < end,
                RestaurantOrder.status.not_in(CANCELLED),
            )
        ).all()
        resto_delivered = [r for r in resto if r.status in DELIVERED]
        customers = {o.user_id for _, o in shop_orders if o.user_id} | {r.user_id for r in resto if r.user_id}
        rows.append(
            ProgramReportRow(
                vendor_id=vid,
                business_name=p.business_name,
                city=p.city,
                activity_type=p.activity_type,
                formula=_formula(p, now),
                joined_on=(p.created_at.date() if getattr(p, "created_at", None) else date.today()).isoformat(),
                products_online=int(products),
                views=int(views),
                contacts=int(contacts),
                orders=len(shop_orders) + len(resto),
                orders_delivered=len(shop_delivered) + len(resto_delivered),
                sales_delivered=round(
                    sum(float(f.vendor_amount or 0) + float(f.commission_amount or 0) for f, _ in shop_delivered)
                    + sum(float(r.total_amount or 0) for r in resto_delivered),
                    2,
                ),
                customers=len(customers),
            )
        )
    return ProgramReport(
        tag=clean,
        month=month,
        rows=rows,
        vendors=len(rows),
        active_shops=sum(1 for r in rows if r.products_online >= 5),
        products_online=sum(r.products_online for r in rows),
        views=sum(r.views for r in rows),
        contacts=sum(r.contacts for r in rows),
        orders=sum(r.orders for r in rows),
        orders_delivered=sum(r.orders_delivered for r in rows),
        sales_delivered=round(sum(r.sales_delivered for r in rows), 2),
        vendors_with_order=sum(1 for r in rows if r.orders > 0),
    )

