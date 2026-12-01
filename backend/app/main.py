from collections.abc import Awaitable, Callable
import logging
from pathlib import Path
import shutil

from fastapi import BackgroundTasks, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import GZipMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import ValidationError
from sqlalchemy import func, select, text
from sqlalchemy.exc import OperationalError

from app import models as _models  # noqa: F401
from app.config import get_settings
from app.core.messages_fr import to_french
from app.core.csrf import enforce_csrf
from app.core.security import hash_password
from app.core.exceptions import DomainError
from app.database import Base, engine
from app.database import SessionLocal
from app.models.product import Price, Product
from app.models.user import User
from app.models.user_preferences import UserPreferences
from app.models.vendor import Vendor
from app.routes.locale import router as locale_router
from app.routes.resellers import router as resellers_router
from app.routes.affiliates import router as affiliates_router
from app.routes.alerts import router as alerts_router
from app.routes.auth import router as auth_router
from app.routes.cart import router as cart_router
from app.routes.catalog import router as catalog_router
from app.routes.orders import router as orders_router
from app.routes.products import router as products_router
from app.routes.reviews import router as reviews_router
from app.routes.seller import router as seller_router
from app.routes.restaurant import router as restaurant_router
from app.routes.media import router as media_router
from app.routes.admin import router as admin_router
from app.routes.admin_finance import router as admin_finance_router
from app.routes.content import router as content_router, admin_router as admin_content_router, ads_router
from app.routes.feedback import router as feedback_router, admin_router as admin_feedback_router
from app.routes.notifications import router as notifications_router
from app.routes.conversations import router as conversations_router
from app.routes.admin_moderation import router as admin_moderation_router
from app.routes.courier import router as courier_router
from app.routes.assistant import router as assistant_router
from app.routes.maintenance import router as maintenance_router
from app.routes.local_services import router as local_services_router
from app.routes.station_space import router as station_space_router
from app.routes.official_lists import router as official_lists_router
from app.routes.payment_methods import router as payment_methods_router
from app.routes.admin_program import router as admin_program_router
from app.services.security_log_service import log_security_event

settings = get_settings()
app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    docs_url=None if settings.is_production() else "/docs",
    openapi_url=None if settings.is_production() else "/openapi.json",
    redoc_url=None if settings.is_production() else "/redoc",
)
logger = logging.getLogger(__name__)

if settings.media_storage_provider.lower() == "local":
    media_dir = Path(settings.media_upload_dir).resolve()
    media_dir.mkdir(parents=True, exist_ok=True)
    bundled_media_dir = Path(__file__).resolve().parents[1] / "uploads"
    if bundled_media_dir.exists() and bundled_media_dir.resolve() != media_dir:
        for source in bundled_media_dir.iterdir():
            if source.is_file():
                destination = media_dir / source.name
                if not destination.exists():
                    shutil.copy2(source, destination)
    app.mount(settings.media_base_url, StaticFiles(directory=str(media_dir)), name="media")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.get_cors_origins(),
    allow_origin_regex=settings.get_cors_origin_regex(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_middleware(GZipMiddleware, minimum_size=800)

_trusted_hosts = (
    ["*"]
    if not settings.is_production()
    else [h.strip() for h in settings.allowed_hosts.split(",") if h.strip()]
)
if _trusted_hosts:
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=_trusted_hosts)


def _bootstrap_database_if_needed() -> None:
    """Initialize schema and seed base marketplace data when DB is empty."""
    def _run_ddl_safely(statement: str) -> None:
        try:
            with engine.begin() as conn:
                conn.execute(text(statement))
        except Exception as exc:  # pragma: no cover - depends on managed DB privileges
            logger.warning("Database bootstrap DDL skipped: %s | statement=%s", exc, statement)

    # Optional extension for text search improvements (safe if unavailable).
    _run_ddl_safely("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    # Keep auth schema compatible on existing databases.
    for statement in (
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS whatsapp_phone VARCHAR(24)",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS role VARCHAR(20) NOT NULL DEFAULT 'user'",
        "ALTER TABLE prices ADD COLUMN IF NOT EXISTS hidden_by_admin BOOLEAN NOT NULL DEFAULT FALSE",
        (
            "CREATE UNIQUE INDEX IF NOT EXISTS ix_users_whatsapp_phone "
            "ON users (whatsapp_phone) WHERE whatsapp_phone IS NOT NULL"
        ),
        "ALTER TABLE seller_profiles ALTER COLUMN phone TYPE VARCHAR(255)",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS activity_type VARCHAR(32) DEFAULT 'shop'",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS storefront_tier VARCHAR(32) DEFAULT 'basic'",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS description VARCHAR(2000)",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS logo_url VARCHAR(1024)",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS cover_image_url VARCHAR(1024)",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS opening_hours VARCHAR(240)",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS whatsapp_contact VARCHAR(40)",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS contact_email VARCHAR(320)",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS gallery_images JSONB DEFAULT '[]'::jsonb",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS service_offerings JSONB DEFAULT '[]'::jsonb",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS room_types JSONB DEFAULT '[]'::jsonb",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS deposit_payment_method VARCHAR(20)",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS deposit_amount DOUBLE PRECISION",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS payout_phone VARCHAR(40)",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS commission_rate_override DOUBLE PRECISION",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS service_fee_override DOUBLE PRECISION",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS seller_subscription_fee_override DOUBLE PRECISION",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS onboarding_fee_paid_at TIMESTAMPTZ",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS subscription_paid_until TIMESTAMPTZ",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS subscription_last_payment_reference VARCHAR(180)",
        (
            "CREATE TABLE IF NOT EXISTS seller_subscription_payments ("
            "id VARCHAR(36) PRIMARY KEY, "
            "seller_profile_id VARCHAR(36) NOT NULL REFERENCES seller_profiles(id) ON DELETE CASCADE, "
            "seller_user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE, "
            "payment_mode VARCHAR(20) NOT NULL, "
            "transaction_reference VARCHAR(180) NOT NULL, "
            "months INTEGER NOT NULL DEFAULT 1, "
            "amount_claimed DOUBLE PRECISION NOT NULL DEFAULT 0, "
            "status VARCHAR(20) NOT NULL DEFAULT 'pending', "
            "admin_note TEXT, "
            "reviewed_by_user_id VARCHAR(36) REFERENCES users(id) ON DELETE SET NULL, "
            "reviewed_at TIMESTAMPTZ, "
            "created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()"
            ")"
        ),
        "CREATE INDEX IF NOT EXISTS ix_seller_subscription_payments_profile ON seller_subscription_payments (seller_profile_id)",
        "CREATE INDEX IF NOT EXISTS ix_seller_subscription_payments_status ON seller_subscription_payments (status)",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS accepts_table_reservations BOOLEAN DEFAULT FALSE",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS accepts_hotel_bookings BOOLEAN DEFAULT FALSE",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS is_enterprise BOOLEAN DEFAULT FALSE",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS offers_transport BOOLEAN DEFAULT FALSE",
        # DEFAULT TRUE => les comptes existants gardent boutique+resto (migration). Les nouveaux
        # profils crees par l'ORM utilisent le defaut Python (False) => Premium part decoche.
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS offers_shop BOOLEAN DEFAULT TRUE",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS offers_restaurant BOOLEAN DEFAULT TRUE",
        "ALTER TABLE restaurant_orders ADD COLUMN IF NOT EXISTS delivery_fee DOUBLE PRECISION DEFAULT 0",
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS fee_breakdown JSONB",
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS gateway_payment_reference VARCHAR(120)",
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS delivery_address VARCHAR(255)",
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS delivery_phone VARCHAR(40)",
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS delivery_district VARCHAR(120)",
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS courier_user_id VARCHAR(36) REFERENCES users(id) ON DELETE SET NULL",
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS courier_assigned_at TIMESTAMPTZ",
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS delivered_at TIMESTAMPTZ",
        "CREATE INDEX IF NOT EXISTS ix_orders_courier_user_id ON orders (courier_user_id)",
        "CREATE UNIQUE INDEX IF NOT EXISTS ix_orders_gateway_payment_reference ON orders (gateway_payment_reference) WHERE gateway_payment_reference IS NOT NULL",
        "ALTER TABLE restaurant_orders ADD COLUMN IF NOT EXISTS payment_reference VARCHAR(40)",
        "ALTER TABLE restaurant_orders ADD COLUMN IF NOT EXISTS gateway_payment_reference VARCHAR(120)",
        "CREATE UNIQUE INDEX IF NOT EXISTS ix_restaurant_orders_gateway_payment_reference ON restaurant_orders (gateway_payment_reference) WHERE gateway_payment_reference IS NOT NULL",
        "ALTER TABLE restaurant_orders ADD COLUMN IF NOT EXISTS payment_status VARCHAR(20) DEFAULT 'pending'",
        "ALTER TABLE restaurant_orders ADD COLUMN IF NOT EXISTS payment_confirmed_at TIMESTAMPTZ",
        "ALTER TABLE restaurant_orders ADD COLUMN IF NOT EXISTS fee_breakdown JSONB",
        "ALTER TABLE restaurant_order_items ADD COLUMN IF NOT EXISTS customer_note VARCHAR(500)",
        "ALTER TABLE restaurant_reservations ADD COLUMN IF NOT EXISTS deposit_amount DOUBLE PRECISION DEFAULT 0",
        "ALTER TABLE restaurant_reservations ADD COLUMN IF NOT EXISTS deposit_payment_method VARCHAR(20)",
        "ALTER TABLE restaurant_reservations ADD COLUMN IF NOT EXISTS transaction_reference VARCHAR(180)",
        "ALTER TABLE restaurant_reservations ADD COLUMN IF NOT EXISTS payment_status VARCHAR(20) DEFAULT 'paid'",
        "ALTER TABLE hotel_bookings ADD COLUMN IF NOT EXISTS payment_status VARCHAR(20) DEFAULT 'paid'",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS max_products_basic_tier INTEGER DEFAULT 10",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS free_plan_max_products INTEGER NOT NULL DEFAULT 5",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS transport_base_subscription DOUBLE PRECISION NOT NULL DEFAULT 15000",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS transport_included_lines INTEGER NOT NULL DEFAULT 5",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS transport_extra_line_price DOUBLE PRECISION NOT NULL DEFAULT 1000",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS transport_ticket_commission_percent DOUBLE PRECISION NOT NULL DEFAULT 8",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS billing_mode VARCHAR(20) NOT NULL DEFAULT 'subscription'",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS ticket_commission_percent DOUBLE PRECISION",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS free_plan_commission_rate DOUBLE PRECISION NOT NULL DEFAULT 0.05",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS welcome_title VARCHAR(80)",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS welcome_message TEXT",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS whatsapp_group_url VARCHAR(300)",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS whatsapp_channel_url VARCHAR(300)",
        "ALTER TABLE order_fulfillments ADD COLUMN IF NOT EXISTS vendor_amount DOUBLE PRECISION NOT NULL DEFAULT 0",
        "ALTER TABLE order_fulfillments ADD COLUMN IF NOT EXISTS commission_rate DOUBLE PRECISION NOT NULL DEFAULT 0",
        "ALTER TABLE order_fulfillments ADD COLUMN IF NOT EXISTS commission_amount DOUBLE PRECISION NOT NULL DEFAULT 0",
        "ALTER TABLE order_fulfillments ADD COLUMN IF NOT EXISTS payout_status VARCHAR(12) NOT NULL DEFAULT 'legacy'",
        "ALTER TABLE order_fulfillments ADD COLUMN IF NOT EXISTS paid_out_at TIMESTAMP WITH TIME ZONE",
        "ALTER TABLE order_fulfillments ADD COLUMN IF NOT EXISTS payout_reference VARCHAR(120)",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS platform_wallet_phone VARCHAR(40)",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS seller_subscription_fee_shop DOUBLE PRECISION DEFAULT 5000",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS seller_subscription_fee_restaurant DOUBLE PRECISION DEFAULT 5000",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS seller_subscription_fee_premium DOUBLE PRECISION DEFAULT 5000",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS finance_counters_reset_at TIMESTAMPTZ",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS seller_trial_days INTEGER NOT NULL DEFAULT 0",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS seller_launch_discount_percent DOUBLE PRECISION NOT NULL DEFAULT 0",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS ad_click_counters_reset_at TIMESTAMPTZ",
        "ALTER TABLE user_preferences ADD COLUMN IF NOT EXISTS country_code VARCHAR(2) NOT NULL DEFAULT 'NE'",
        "ALTER TABLE user_preferences ADD COLUMN IF NOT EXISTS region VARCHAR(120)",
        "ALTER TABLE user_preferences ADD COLUMN IF NOT EXISTS preferred_language VARCHAR(5) NOT NULL DEFAULT 'fr'",
        "ALTER TABLE user_preferences ADD COLUMN IF NOT EXISTS notify_email BOOLEAN NOT NULL DEFAULT TRUE",
        "ALTER TABLE user_preferences ADD COLUMN IF NOT EXISTS notify_whatsapp BOOLEAN NOT NULL DEFAULT TRUE",
        "ALTER TABLE order_items ADD COLUMN IF NOT EXISTS reseller_listing_id VARCHAR(36)",
        "ALTER TABLE order_items ADD COLUMN IF NOT EXISTS reseller_user_id VARCHAR(36)",
        "ALTER TABLE order_items ADD COLUMN IF NOT EXISTS reseller_margin DOUBLE PRECISION NOT NULL DEFAULT 0",
        "ALTER TABLE order_items ADD COLUMN IF NOT EXISTS reseller_commission DOUBLE PRECISION NOT NULL DEFAULT 0",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS reseller_subscription_fee DOUBLE PRECISION NOT NULL DEFAULT 500",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS reseller_commission_percent DOUBLE PRECISION NOT NULL DEFAULT 10",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS affiliate_commission_percent DOUBLE PRECISION NOT NULL DEFAULT 3",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS affiliate_seller_share_percent DOUBLE PRECISION NOT NULL DEFAULT 20",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS affiliate_seller_share_months INTEGER NOT NULL DEFAULT 6",
        # Règle officielle du programme (nov. 2026) : 20 % pendant 6 mois. Passage unique de 12 à 6 mois ;
        # ensuite l'admin reste libre de changer la durée (le drapeau empêche de réécraser son choix).
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS affiliate_months_rule_2026_11 BOOLEAN NOT NULL DEFAULT FALSE",
        "UPDATE global_settings SET affiliate_seller_share_months = 6, affiliate_months_rule_2026_11 = TRUE WHERE affiliate_months_rule_2026_11 = FALSE",
        "ALTER TABLE global_settings ALTER COLUMN affiliate_seller_share_months SET DEFAULT 6",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS affiliate_customer_bonus DOUBLE PRECISION NOT NULL DEFAULT 250",
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS affiliate_user_id VARCHAR(36)",
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS affiliate_commission DOUBLE PRECISION NOT NULL DEFAULT 0",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS affiliate_hold_days INTEGER NOT NULL DEFAULT 30",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS auto_receipt_hours INTEGER NOT NULL DEFAULT 72",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS pharmacy_delivery_phone VARCHAR(40)",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS fuel_delivery_phone VARCHAR(40)",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS fuel_included_outlets INTEGER NOT NULL DEFAULT 3",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS fuel_tier1_price DOUBLE PRECISION NOT NULL DEFAULT 2000",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS fuel_tier2_price DOUBLE PRECISION NOT NULL DEFAULT 1500",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS fuel_tier3_price DOUBLE PRECISION NOT NULL DEFAULT 1000",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS fuel_network_flat DOUBLE PRECISION NOT NULL DEFAULT 50000",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS fuel_base_subscription DOUBLE PRECISION NOT NULL DEFAULT 0",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS fuel_tier1_until INTEGER NOT NULL DEFAULT 10",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS fuel_tier2_until INTEGER NOT NULL DEFAULT 30",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS fuel_fresh_hours INTEGER NOT NULL DEFAULT 4",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS station_tasks_ran_at TIMESTAMP WITH TIME ZONE",
        "ALTER TABLE fuel_outlets ADD COLUMN IF NOT EXISTS reminded_at TIMESTAMP WITH TIME ZONE",
        "ALTER TABLE fuel_outlets ADD COLUMN IF NOT EXISTS opening_hours VARCHAR(120)",
        "ALTER TABLE fuel_outlets ADD COLUMN IF NOT EXISTS services JSONB",
        "ALTER TABLE fuel_outlets ADD COLUMN IF NOT EXISTS info_updated_at TIMESTAMP WITH TIME ZONE",
        "ALTER TABLE fuel_outlets ADD COLUMN IF NOT EXISTS on_duty BOOLEAN NOT NULL DEFAULT false",
        "ALTER TABLE fuel_outlets ADD COLUMN IF NOT EXISTS duty_until DATE",
        "ALTER TABLE fuel_outlets ADD COLUMN IF NOT EXISTS duty_updated_at TIMESTAMP WITH TIME ZONE",
        "ALTER TABLE fuel_outlet_managers ADD COLUMN IF NOT EXISTS assigned_by VARCHAR(36)",
        "ALTER TABLE station_reports ADD COLUMN IF NOT EXISTS resolved_at TIMESTAMP WITH TIME ZONE",
        "ALTER TABLE station_reports ADD COLUMN IF NOT EXISTS resolved_by VARCHAR(36)",
        "ALTER TABLE station_reports ADD COLUMN IF NOT EXISTS resolution VARCHAR(300)",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS fuel_reminded_at TIMESTAMP WITH TIME ZONE",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS fuel_report_month VARCHAR(7)",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS local_delivery_cities VARCHAR(400) NOT NULL DEFAULT 'Niamey'",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS service_kind VARCHAR(20)",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS on_duty BOOLEAN NOT NULL DEFAULT FALSE",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS duty_start DATE",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS duty_end DATE",
        # Visibilité prioritaire (admin) : en tête des listes jusqu'à cette date.
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS priority_until TIMESTAMPTZ",
        # Annuaire des pharmacies : fiche OpenStreetMap d'origine (annuaire national, sans doublon).
        "ALTER TABLE pharmacy_directory ADD COLUMN IF NOT EXISTS osm_id VARCHAR(24)",
        "CREATE INDEX IF NOT EXISTS ix_pharmacy_directory_osm_id ON pharmacy_directory (osm_id)",
        # Position GPS de livraison donnée par le client (commandes et repas).
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS delivery_latitude DOUBLE PRECISION",
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS delivery_longitude DOUBLE PRECISION",
        "ALTER TABLE restaurant_orders ADD COLUMN IF NOT EXISTS delivery_latitude DOUBLE PRECISION",
        "ALTER TABLE restaurant_orders ADD COLUMN IF NOT EXISTS delivery_longitude DOUBLE PRECISION",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS duty_updated_at TIMESTAMPTZ",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS fuel_status JSONB",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS fuel_updated_at TIMESTAMPTZ",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS latitude DOUBLE PRECISION",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS longitude DOUBLE PRECISION",
        "CREATE INDEX IF NOT EXISTS ix_seller_profiles_service_kind ON seller_profiles (service_kind)",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS affiliate_min_payout DOUBLE PRECISION NOT NULL DEFAULT 2000",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS affiliate_new_account_monthly_cap DOUBLE PRECISION NOT NULL DEFAULT 25000",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS affiliate_max_referrals_per_day INTEGER NOT NULL DEFAULT 15",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS ambassador_first_month_percent DOUBLE PRECISION NOT NULL DEFAULT 50",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS ambassador_tier2_shops INTEGER NOT NULL DEFAULT 10",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS ambassador_tier2_percent DOUBLE PRECISION NOT NULL DEFAULT 25",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS ambassador_tier3_shops INTEGER NOT NULL DEFAULT 25",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS ambassador_tier3_percent DOUBLE PRECISION NOT NULL DEFAULT 30",
        "ALTER TABLE global_settings ADD COLUMN IF NOT EXISTS ambassador_monthly_top_bonus DOUBLE PRECISION NOT NULL DEFAULT 10000",
        "ALTER TABLE affiliate_accounts ADD COLUMN IF NOT EXISTS tier VARCHAR(20) NOT NULL DEFAULT 'affiliate'",
        "ALTER TABLE affiliate_accounts ADD COLUMN IF NOT EXISTS status VARCHAR(20) NOT NULL DEFAULT 'active'",
        "ALTER TABLE affiliate_accounts ADD COLUMN IF NOT EXISTS admin_note VARCHAR(500)",
        "ALTER TABLE affiliate_accounts ADD COLUMN IF NOT EXISTS device_hash VARCHAR(64)",
        "ALTER TABLE affiliate_accounts ADD COLUMN IF NOT EXISTS last_ip_hash VARCHAR(64)",
        "ALTER TABLE affiliate_accounts ADD COLUMN IF NOT EXISTS payout_method VARCHAR(20)",
        "ALTER TABLE affiliate_accounts ADD COLUMN IF NOT EXISTS payout_phone VARCHAR(24)",
        "ALTER TABLE affiliate_accounts ADD COLUMN IF NOT EXISTS ambassador_applied_at TIMESTAMPTZ",
        "ALTER TABLE affiliate_accounts ADD COLUMN IF NOT EXISTS ambassador_application VARCHAR(600)",
        "ALTER TABLE affiliate_referrals ADD COLUMN IF NOT EXISTS ip_hash VARCHAR(64)",
        "ALTER TABLE affiliate_referrals ADD COLUMN IF NOT EXISTS device_hash VARCHAR(64)",
        "ALTER TABLE affiliate_referrals ADD COLUMN IF NOT EXISTS flag VARCHAR(200)",
        "ALTER TABLE affiliate_earnings ADD COLUMN IF NOT EXISTS status VARCHAR(20) NOT NULL DEFAULT 'available'",
        "ALTER TABLE affiliate_earnings ADD COLUMN IF NOT EXISTS source_user_id VARCHAR(36)",
        "ALTER TABLE affiliate_earnings ADD COLUMN IF NOT EXISTS percent DOUBLE PRECISION",
        "ALTER TABLE affiliate_earnings ADD COLUMN IF NOT EXISTS note VARCHAR(300)",
        "ALTER TABLE affiliate_earnings ADD COLUMN IF NOT EXISTS available_at TIMESTAMPTZ",
        "ALTER TABLE affiliate_earnings ADD COLUMN IF NOT EXISTS payout_id VARCHAR(36)",
        "ALTER TABLE affiliate_earnings ADD COLUMN IF NOT EXISTS decided_by_user_id VARCHAR(36)",
        "ALTER TABLE affiliate_earnings ADD COLUMN IF NOT EXISTS decided_at TIMESTAMPTZ",
        "CREATE INDEX IF NOT EXISTS ix_affiliate_earnings_status ON affiliate_earnings (status)",
        "CREATE INDEX IF NOT EXISTS ix_affiliate_earnings_source_user_id ON affiliate_earnings (source_user_id)",
        "CREATE INDEX IF NOT EXISTS ix_affiliate_earnings_payout_id ON affiliate_earnings (payout_id)",
        "CREATE INDEX IF NOT EXISTS ix_affiliate_accounts_device_hash ON affiliate_accounts (device_hash)",
        "ALTER TABLE restaurant_menu_items ADD COLUMN IF NOT EXISTS category VARCHAR(60) NOT NULL DEFAULT 'Plats'",
        "ALTER TABLE restaurant_menu_items ADD COLUMN IF NOT EXISTS sort_order INTEGER NOT NULL DEFAULT 0",
        "ALTER TABLE restaurant_menu_items ADD COLUMN IF NOT EXISTS sold_out BOOLEAN NOT NULL DEFAULT FALSE",
        "ALTER TABLE restaurant_menu_items ADD COLUMN IF NOT EXISTS archived BOOLEAN NOT NULL DEFAULT FALSE",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS weekly_hours JSONB",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS orders_paused BOOLEAN NOT NULL DEFAULT FALSE",
        "ALTER TABLE seller_profiles ADD COLUMN IF NOT EXISTS program_tag VARCHAR(40)",
        "CREATE INDEX IF NOT EXISTS ix_seller_profiles_program_tag ON seller_profiles (program_tag)",
        "ALTER TABLE hotel_bookings ADD COLUMN IF NOT EXISTS departure_time VARCHAR(5)",
        (
            "CREATE TABLE IF NOT EXISTS media_files ("
            "id VARCHAR(36) PRIMARY KEY, "
            "filename VARCHAR(260) NOT NULL UNIQUE, "
            "content_type VARCHAR(120) NOT NULL, "
            "data BYTEA NOT NULL, "
            "size_bytes INTEGER NOT NULL, "
            "created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()"
            ")"
        ),
        "CREATE INDEX IF NOT EXISTS ix_media_files_filename ON media_files (filename)",
        "CREATE INDEX IF NOT EXISTS ix_order_items_product_id ON order_items (product_id)",
        "CREATE INDEX IF NOT EXISTS ix_order_items_vendor_id ON order_items (vendor_id)",
        "CREATE INDEX IF NOT EXISTS ix_refresh_tokens_user_id ON refresh_tokens (user_id)",
        (
            "CREATE TABLE IF NOT EXISTS seller_pending_registrations ("
            "id VARCHAR(36) PRIMARY KEY, "
            "full_name VARCHAR(255) NOT NULL, "
            "identifier VARCHAR(320) NOT NULL, "
            "hashed_password VARCHAR(255) NOT NULL, "
            "business_name VARCHAR(255), "
            "activity_type VARCHAR(32) DEFAULT 'shop', "
            "storefront_tier VARCHAR(32) DEFAULT 'basic', "
            "payment_mode VARCHAR(20), "
            "months INTEGER DEFAULT 1, "
            "transaction_reference VARCHAR(180), "
            "submitted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), "
            "status VARCHAR(20) DEFAULT 'pending', "
            "admin_note TEXT, "
            "reviewed_at TIMESTAMPTZ, "
            "reviewed_by_user_id VARCHAR(36)"
            ")"
        ),
        "CREATE INDEX IF NOT EXISTS ix_seller_pending_reg_status ON seller_pending_registrations (status)",
        # Messages de l'equipe jusqu'a 2000 caracteres (500 provoquait une erreur a l'envoi).
        "ALTER TABLE app_notifications ALTER COLUMN body TYPE VARCHAR(2000)",
        (
            "UPDATE global_settings SET "
            "seller_subscription_fee_shop = COALESCE(seller_subscription_fee_shop, seller_subscription_fee, 5000), "
            "seller_subscription_fee_restaurant = COALESCE(seller_subscription_fee_restaurant, seller_subscription_fee, 5000), "
            "seller_subscription_fee_premium = COALESCE(seller_subscription_fee_premium, seller_subscription_fee, 5000)"
        ),
        # Pharmacies et stations : ni boutique, ni restaurant, ni reservations (options hors sujet retirees).
        (
            "UPDATE seller_profiles SET offers_shop = FALSE, offers_restaurant = FALSE, "
            "accepts_hotel_bookings = FALSE, accepts_table_reservations = FALSE, deposit_amount = NULL "
            "WHERE service_kind IN ('pharmacy', 'fuel_station') AND (offers_shop OR offers_restaurant "
            "OR accepts_hotel_bookings OR accepts_table_reservations OR deposit_amount IS NOT NULL)"
        ),
    ):
        _run_ddl_safely(statement)

    Base.metadata.create_all(bind=engine)

    db = SessionLocal()
    try:
        product_count = db.scalar(select(func.count()).select_from(Product)) or 0
        vendor_count = db.scalar(select(func.count()).select_from(Vendor)) or 0
        price_count = db.scalar(select(func.count()).select_from(Price)) or 0
    finally:
        db.close()

    if product_count > 0 and vendor_count > 0 and price_count > 0:
        return

    if not settings.should_seed_demo_data():
        logger.info("Database empty detected, demo seeding disabled.")
        return

    from seed_demo_storefronts import main as seed_storefronts_main
    from seed_demo_restaurants import main as seed_restaurants_main

    logger.info("Database empty detected, running curated storefront demo seed.")
    seed_storefronts_main()
    logger.info("Running curated restaurant demo seed.")
    seed_restaurants_main()


def _ensure_admin_account() -> None:
    admin_password = settings.admin_password
    if not admin_password:
        return

    db = SessionLocal()
    try:
        admin_email = settings.admin_email.strip().lower()
        admin_user = db.scalar(select(User).where(User.email == admin_email))
        if admin_user is None:
            admin_user = User(
                email=admin_email,
                full_name="Admin Amazer",
                hashed_password=hash_password(admin_password),
                is_active=True,
                role="admin",
            )
            db.add(admin_user)
            db.flush()
        else:
            admin_user.email = admin_email
            admin_user.is_active = True
            admin_user.role = "admin"
            if settings.admin_sync_password_on_startup:
                admin_user.hashed_password = hash_password(admin_password)
            if not admin_user.full_name.strip():
                admin_user.full_name = "Admin Amazer"

        if db.scalar(select(UserPreferences).where(UserPreferences.user_id == admin_user.id)) is None:
            db.add(UserPreferences(user_id=admin_user.id, preferred_currency="XOF"))

        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _assign_missing_categories() -> None:
    """Range automatiquement les produits publies sans categorie (filtres de l'accueil)."""
    from app.services.category_classifier import assign_missing_categories

    db = SessionLocal()
    try:
        updated = assign_missing_categories(db)
        if updated:
            logger.info("Categories attribuees automatiquement a %s produit(s).", updated)
    except Exception:  # noqa: BLE001 - ne doit jamais empecher le demarrage
        db.rollback()
        logger.exception("Attribution automatique des categories impossible.")
    finally:
        db.close()


def _backfill_affiliate_ledger() -> None:
    """Bonus clients deja livres (ancien calcul) inscrits une fois au registre des gains d'affiliation."""
    from app.services.affiliate_service import backfill_delivered_bonuses

    db = SessionLocal()
    try:
        added = backfill_delivered_bonuses(db)
        db.commit()
        if added:
            logger.info("Registre d'affiliation : %s bonus repris.", added)
    except Exception:  # noqa: BLE001 - ne doit jamais empecher le demarrage
        db.rollback()
        logger.exception("Reprise du registre d'affiliation impossible.")
    finally:
        db.close()


def _seed_official_lists() -> None:
    """Listes officielles recues (gardes, approvisionnements) : inserees une seule fois."""
    from app.routes.official_lists import seed_official_lists

    db = SessionLocal()
    try:
        seed_official_lists(db)
    except Exception:  # noqa: BLE001 - ne bloque jamais le demarrage
        db.rollback()
        logger.exception("Insertion des listes officielles impossible.")
    finally:
        db.close()


def _database_reachable() -> bool:
    """Vrai si la base répond. Une base coupée (quota, panne) ne doit pas empêcher le serveur de démarrer."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:  # noqa: BLE001 - toute erreur de connexion = base injoignable
        logger.exception("Base de données injoignable au démarrage : préparation de la base reportée au prochain démarrage.")
        return False


@app.on_event("startup")
def on_startup() -> None:
    db_ok = _database_reachable()
    if db_ok:
        if settings.bootstrap_on_startup:
            _bootstrap_database_if_needed()
        _ensure_admin_account()
        _assign_missing_categories()
        _backfill_affiliate_ledger()
        _seed_official_lists()
    if settings.app_env.lower() not in ("test", "testing"):
        # Fin des promotions et rappels de paiements : dans la tâche horaire (_periodic_tasks_if_due),
        # pour ne pas réveiller la base toutes les 15 minutes (quota mensuel Neon).
        from app.services.keep_awake import start_keep_awake_worker

        start_keep_awake_worker()
    if db_ok and settings.is_production() and settings.curated_public_catalog_mode:
        from seed_demo_storefronts import main as seed_storefronts_main
        from seed_demo_restaurants import main as seed_restaurants_main

        logger.info("Ensuring curated public demo storefronts in production.")
        seed_storefronts_main()
        logger.info("Ensuring curated public demo restaurant in production.")
        seed_restaurants_main()


@app.get("/health")
def health_check() -> dict[str, str]:
    """Point de controle pour hebergeurs (Render, etc.) sans dependance base."""
    return {"status": "ok"}


def _station_tasks_once_per_hour() -> None:
    """Relances et rapports des stations : un seul passage par heure, meme si /ping est appele souvent."""
    from datetime import UTC, datetime, timedelta
    from sqlalchemy import or_, update
    from app.models.global_settings import GlobalSettings
    from app.services.station_tasks import run_station_tasks

    db = SessionLocal()
    try:
        now = datetime.now(UTC)
        claimed = db.execute(
            update(GlobalSettings)
            .where(or_(GlobalSettings.station_tasks_ran_at.is_(None), GlobalSettings.station_tasks_ran_at < now - timedelta(minutes=55)))
            .values(station_tasks_ran_at=now)
        )
        db.commit()
        if claimed.rowcount:
            try:
                _expire_subscriptions(db, now)
            except Exception:  # noqa: BLE001 - n'empêche pas les autres tâches
                db.rollback()
                logger.exception("Fin des abonnements échus impossible.")
            from app.services.payment_wait_alerts import _run_once as payment_wait_run_once
            from app.services.promo_service import _run_expiry_once

            _run_expiry_once()
            payment_wait_run_once()
            run_station_tasks(db, now)
            # Résumé du matin de l'admin (une fois par jour, après 7 h à Niamey).
            from app.services import admin_brief, daily_maintenance

            admin_brief.maybe_send(db, now)
            # Rappels d'abonnement aux vendeurs (en journée) et nettoyage : plus besoin du cron GitHub.
            daily_maintenance.run(db, now)
    except Exception:  # noqa: BLE001 - une tache ratee ne doit jamais casser /ping
        db.rollback()
        logger.exception("Taches des stations impossibles.")
    finally:
        db.close()


def _expire_subscriptions(db, now) -> None:
    """Abonnements échus : boutiques en formule gratuite ; restaurants et Premium hors ligne jusqu'au réabonnement."""
    from sqlalchemy import update
    from app.models.product import Price
    from app.models.seller_profile import SellerProfile
    from app.services import shop_plan_service as shop_plan

    expired_profiles = db.scalars(
        select(SellerProfile).where(
            SellerProfile.subscription_paid_until.is_not(None),
            SellerProfile.subscription_paid_until < now,
        )
    ).all()
    expired_vendor_ids = []
    for expired in expired_profiles:
        if shop_plan.is_free_plan(expired, now):
            shop_plan.apply_free_plan(db, expired)
        else:
            expired_vendor_ids.append(expired.vendor_id)
    db.commit()
    if expired_vendor_ids:
        db.execute(
            update(Vendor)
            .where(Vendor.id.in_(expired_vendor_ids), Vendor.is_active.is_(True))
            .values(is_active=False)
        )
        db.execute(
            update(Price)
            .where(Price.vendor_id.in_(expired_vendor_ids), Price.is_active.is_(True))
            .values(is_active=False)
        )
        db.commit()


_last_periodic_run = 0.0
PERIODIC_MIN_SECONDS = 55 * 60
# Nuit à Niamey (UTC+1) : de 0 h à 6 h, aucune tâche automatique, la base peut dormir.
NIGHT_HOURS_NIAMEY = range(0, 6)


def _periodic_tasks_if_due() -> None:
    """Tâches automatiques au plus une fois par heure, sans toucher la base entre deux passages."""
    import time
    from datetime import UTC, datetime, timedelta

    global _last_periodic_run
    if time.monotonic() - _last_periodic_run < PERIODIC_MIN_SECONDS:
        return
    if (datetime.now(UTC) + timedelta(hours=1)).hour in NIGHT_HOURS_NIAMEY:
        return
    _last_periodic_run = time.monotonic()
    _station_tasks_once_per_hour()


@app.get("/ping")
def ping(background_tasks: BackgroundTasks) -> dict[str, str]:
    """Garde le serveur éveillé sans réveiller la base ; les tâches automatiques passent au plus une fois par heure."""
    background_tasks.add_task(_periodic_tasks_if_due)
    return {"pong": "ok"}


@app.exception_handler(DomainError)
def domain_error_handler(_: Request, exc: DomainError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": to_french(exc.message), "code": exc.code},
    )


def _safe_validation_errors(exc: ValidationError | RequestValidationError) -> list[dict]:
    """Rend les erreurs Pydantic v2 serialisables ET sures a renvoyer au client.

    Deux problemes dans `exc.errors()` brut :

    1. `ctx` contient l'exception d'origine (ex. ValueError). `json.dumps` echoue
       alors avec "Object of type ValueError is not JSON serializable", le 422
       se transforme en 500 et la vraie cause est masquee (observe en production
       sur POST /auth/login le 2026-07-05).
    2. `input` contient la valeur soumise. Sur /auth/login, une erreur de
       validation sur le mot de passe le renverrait **en clair** au client et
       dans les journaux. On ne le renvoie jamais.

    On conserve `loc`, `msg` et `type` : suffisant pour que le client sache quel
    champ corriger.
    """
    cleaned: list[dict] = []
    for err in exc.errors():
        item = {k: v for k, v in err.items() if k not in ("input", "url")}
        ctx = item.get("ctx")
        if isinstance(ctx, dict):
            item["ctx"] = {k: str(v) for k, v in ctx.items()}
        cleaned.append(item)
    return cleaned


@app.exception_handler(ValidationError)
def validation_exception_handler(_: Request, exc: ValidationError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": _safe_validation_errors(exc)})


@app.exception_handler(RequestValidationError)
def request_validation_exception_handler(
    _: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": _safe_validation_errors(exc)})


@app.exception_handler(OperationalError)
def database_unavailable_handler(request: Request, exc: OperationalError) -> JSONResponse:
    """Base injoignable (quota, panne, coupure réseau) : message clair et code 503, sans alerte à chaque requête."""
    logging.getLogger(__name__).error("Base injoignable sur %s %s : %s", request.method, request.url.path, type(exc.orig).__name__)
    return JSONResponse(
        status_code=503,
        content={
            "detail": "AMAZER est momentanément indisponible. Réessayez dans quelques minutes.",
            "code": "service_unavailable",
        },
        headers={"Retry-After": "300"},
    )


@app.exception_handler(Exception)
def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Filet de securite : toute erreur inattendue (500) est loguee ET notifiee a
    l'admin (in-app + push). Les erreurs metier/validation gardent leurs handlers
    dedies (plus specifiques) et ne passent pas ici."""
    logging.getLogger(__name__).exception("Unhandled error on %s %s", request.method, request.url.path)
    try:
        from app.services.error_alert_service import alert_admin_error

        alert_admin_error(path=str(request.url.path), method=request.method, exc=exc)
    except Exception:
        pass
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal Server Error", "code": "internal_error"},
    )


app.include_router(auth_router, prefix=settings.api_prefix)
app.include_router(alerts_router, prefix=settings.api_prefix)
app.include_router(products_router, prefix=settings.api_prefix)
app.include_router(reviews_router, prefix=settings.api_prefix)
app.include_router(cart_router, prefix=settings.api_prefix)
app.include_router(catalog_router, prefix=settings.api_prefix)
app.include_router(seller_router, prefix=settings.api_prefix)
app.include_router(orders_router, prefix=settings.api_prefix)
app.include_router(restaurant_router, prefix=settings.api_prefix)
app.include_router(media_router, prefix=settings.api_prefix)
app.include_router(admin_finance_router, prefix=settings.api_prefix)
app.include_router(admin_program_router, prefix=settings.api_prefix)
app.include_router(admin_router, prefix=settings.api_prefix)
app.include_router(content_router, prefix=settings.api_prefix)
app.include_router(admin_content_router, prefix=settings.api_prefix)
app.include_router(ads_router, prefix=settings.api_prefix)
app.include_router(feedback_router, prefix=settings.api_prefix)
app.include_router(admin_feedback_router, prefix=settings.api_prefix)
app.include_router(notifications_router, prefix=settings.api_prefix)
app.include_router(conversations_router, prefix=settings.api_prefix)
app.include_router(admin_moderation_router, prefix=settings.api_prefix)
app.include_router(courier_router, prefix=settings.api_prefix)
app.include_router(locale_router, prefix=settings.api_prefix)
app.include_router(resellers_router, prefix=settings.api_prefix)
app.include_router(affiliates_router, prefix=settings.api_prefix)
app.include_router(assistant_router, prefix=settings.api_prefix)
app.include_router(maintenance_router, prefix=settings.api_prefix)
app.include_router(local_services_router, prefix=settings.api_prefix)
app.include_router(station_space_router, prefix=settings.api_prefix)
app.include_router(official_lists_router, prefix=settings.api_prefix)
app.include_router(payment_methods_router, prefix=settings.api_prefix)


@app.middleware("http")
async def security_access_logger(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    if request.method in {"POST", "PUT", "PATCH", "DELETE"} and request.url.path.startswith(
        settings.api_prefix
    ):
        csrf_exempt_paths = {
            f"{settings.api_prefix}/auth/login",
            f"{settings.api_prefix}/auth/register",
            f"{settings.api_prefix}/auth/refresh",
            f"{settings.api_prefix}/auth/verify-account",
            # App mobile (Capacitor) : en-tête Bearer sans cookie csrf — évite les rejets si un proxy envoie des cookies partiels.
            f"{settings.api_prefix}/auth/logout",
            f"{settings.api_prefix}/notifications/register-token",
        }
        if request.url.path not in csrf_exempt_paths:
            try:
                enforce_csrf(request)
            except DomainError as exc:
                return JSONResponse(
                    status_code=exc.status_code,
                    content={"detail": to_french(exc.message), "code": exc.code},
                )
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault(
        "Permissions-Policy",
        "camera=(), microphone=(), geolocation=()",
    )
    if settings.is_production():
        response.headers.setdefault(
            "Strict-Transport-Security",
            "max-age=63072000; includeSubDomains; preload",
        )
    path = request.url.path
    if path.startswith(f"{settings.api_prefix}/admin") or path.startswith(f"{settings.api_prefix}/seller"):
        db = SessionLocal()
        try:
            log_security_event(
                db,
                event_type="sensitive_api_access",
                ip_address=request.client.host if request.client else None,
                path=path,
                details={"method": request.method, "status_code": response.status_code},
            )
            db.commit()
        finally:
            db.close()
    return response
