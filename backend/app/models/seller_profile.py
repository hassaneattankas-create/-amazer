from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING
from uuid import uuid4

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.vendor import Vendor


class SellerProfile(Base):
    __tablename__ = "seller_profiles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    vendor_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("vendors.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    business_name: Mapped[str] = mapped_column(String(140), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Numero (Nita/Amana) sur lequel le vendeur recoit les versements de ses clients.
    # Affiche publiquement sur le mini-site au moment du paiement => stocke en clair.
    payout_phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    city: Mapped[str] = mapped_column(String(80), nullable=False, default="Niamey")
    address: Mapped[str | None] = mapped_column(String(220), nullable=True)
    activity_type: Mapped[str] = mapped_column(String(32), nullable=False, default="shop")
    storefront_tier: Mapped[str] = mapped_column(String(32), nullable=False, default="basic")
    description: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    logo_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    cover_image_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    opening_hours: Mapped[str | None] = mapped_column(String(240), nullable=True)
    whatsapp_contact: Mapped[str | None] = mapped_column(String(40), nullable=True)
    contact_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    gallery_images: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    service_offerings: Mapped[list[dict[str, str]]] = mapped_column(JSON, nullable=False, default=list)
    room_types: Mapped[list[dict[str, object]]] = mapped_column(JSON, nullable=False, default=list)
    deposit_payment_method: Mapped[str | None] = mapped_column(String(20), nullable=True)
    deposit_amount: Mapped[float | None] = mapped_column(Float, nullable=True)
    commission_rate_override: Mapped[float | None] = mapped_column(Float, nullable=True)
    service_fee_override: Mapped[float | None] = mapped_column(Float, nullable=True)
    seller_subscription_fee_override: Mapped[float | None] = mapped_column(Float, nullable=True)
    onboarding_fee_paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    subscription_paid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    subscription_last_payment_reference: Mapped[str | None] = mapped_column(String(180), nullable=True)
    accepts_table_reservations: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Restaurant : horaires structures {jour: {open, close} | None} et pause des commandes (mode « occupe »).
    weekly_hours: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    orders_paused: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    accepts_hotel_bookings: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Premium Entreprise (sur devis): debloque import/export, reservations et calendrier d'un coup.
    is_enterprise: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Premium: le proprietaire choisit lui-meme d'activer la boutique (produits) et/ou le
    # restaurant (menu). Les comptes Premium existants sont migres a true; les nouveaux a false.
    offers_shop: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    offers_restaurant: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Entreprise de transport: affiche la reservation en mode trajets/billets au lieu de chambres.
    offers_transport: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Facturation choisie par l'admin : "subscription" (abonnement), "commission" (part de chaque billet
    # vendu, sans abonnement) ou "both" (les deux). Utilise pour les compagnies de transport.
    billing_mode: Mapped[str] = mapped_column(String(20), nullable=False, default="subscription", server_default="subscription")
    # Programme partenaire (ex. « FONAP ») : sert au rapport mensuel du partenariat.
    program_tag: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    # Commission par billet propre a la compagnie (en %) ; None = taux general (Admin > Tarifs).
    ticket_commission_percent: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Services de proximite (vitrine Premium, type choisi par l'admin) : "pharmacy" ou "fuel_station".
    service_kind: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # Pharmacie : de garde maintenant (interrupteur) et/ou sur une periode programmee (dates incluses).
    on_duty: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    duty_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    duty_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    duty_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Station : {"super": "available" | "out", "gasoil": ..., "gaz": ...} et heure de mise a jour.
    fuel_status: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    fuel_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Stations : derniere relance « non confirmee » et dernier rapport mensuel envoye (AAAA-MM).
    fuel_reminded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    fuel_report_month: Mapped[str | None] = mapped_column(String(7), nullable=True)
    # Position enregistree sur place par le gerant (itineraire Google Maps exact).
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Visibilité prioritaire choisie par l'admin : en tête des listes et « À la une » jusqu'à cette date.
    priority_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    user: Mapped[User] = relationship("User")
    vendor: Mapped[Vendor] = relationship("Vendor", back_populates="seller_profile")
