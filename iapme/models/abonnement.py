from datetime import datetime
from decimal import Decimal
from enum import Enum

from sqlalchemy import JSON, Boolean, DateTime, Enum as SAEnum, ForeignKey, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base
from ._commun import Horodatage, maintenant


class StatutPaiement(str, Enum):
    EN_ATTENTE = "en_attente"
    REUSSI = "reussi"
    ECHOUE = "echoue"
    REMBOURSE = "rembourse"
    ANNULE = "annule"


class PaiementAbonnement(Horodatage, Base):
    """Paiement d'une période d'abonnement IAPME (passerelles : Stripe, PayPal, Flutterwave, bac à sable)."""
    __tablename__ = "paiements_abonnement"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    entreprise_id: Mapped[int] = mapped_column(ForeignKey("entreprises.id", ondelete="CASCADE"), nullable=False, index=True)
    plan: Mapped[str] = mapped_column(String(20), nullable=False)
    cycle: Mapped[str] = mapped_column(String(10), nullable=False, default="mensuel")      # mensuel | annuel
    fournisseur: Mapped[str] = mapped_column(String(20), nullable=False)
    statut: Mapped[StatutPaiement] = mapped_column(SAEnum(StatutPaiement, name="statut_paiement"), default=StatutPaiement.EN_ATTENTE, nullable=False)
    montant_eur: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)          # prix facturé converti en euros (référence)
    devise: Mapped[str] = mapped_column(String(3), nullable=False, default="EUR")
    montant: Mapped[Decimal] = mapped_column(Numeric(16, 4), nullable=False)               # montant débité dans `devise`
    palier_ppp: Mapped[Decimal] = mapped_column(Numeric(4, 2), nullable=False, default=Decimal("1"))
    reference: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    transaction_externe_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    url_paiement: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    pays_paiement: Mapped[str | None] = mapped_column(String(2), nullable=True)
    alerte: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)           # incohérence pays (contrôle anti-abus PPP)
    date_paiement: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    periode_fin: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class WebhookEvenement(Base):
    """Idempotence : un événement de passerelle n'est traité qu'une seule fois."""
    __tablename__ = "webhooks_evenements"
    __table_args__ = (UniqueConstraint("fournisseur", "evenement_id", name="uq_webhook"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    fournisseur: Mapped[str] = mapped_column(String(20), nullable=False)
    evenement_id: Mapped[str] = mapped_column(String(200), nullable=False)
    type: Mapped[str | None] = mapped_column(String(80), nullable=True)
    recu_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant, nullable=False)
