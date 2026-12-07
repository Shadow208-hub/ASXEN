from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.database import Base
from ._commun import Horodatage


class Entreprise(Horodatage, Base):
    __tablename__ = "entreprises"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    nom: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    telephone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    adresse: Mapped[str | None] = mapped_column(String(255), nullable=True)
    ville: Mapped[str | None] = mapped_column(String(100), nullable=True)
    code_postal: Mapped[str | None] = mapped_column(String(20), nullable=True)
    pays: Mapped[str] = mapped_column(String(2), nullable=False, default="FR")          # ISO 3166-1 alpha-2
    devise: Mapped[str] = mapped_column(String(3), nullable=False, default="EUR")       # devise de gestion
    langue: Mapped[str] = mapped_column(String(5), nullable=False, default="fr")
    fuseau: Mapped[str] = mapped_column(String(60), nullable=False, default="UTC")
    secteur_activite: Mapped[str | None] = mapped_column(String(150), nullable=True)
    site_web: Mapped[str | None] = mapped_column(String(255), nullable=True)
    numero_fiscal: Mapped[str | None] = mapped_column(String(60), nullable=True)
    tva_defaut: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("0"))
    prefixe_facture: Mapped[str] = mapped_column(String(10), nullable=False, default="FAC")
    prefixe_devis: Mapped[str] = mapped_column(String(10), nullable=False, default="DEV")
    prefixe_avoir: Mapped[str] = mapped_column(String(10), nullable=False, default="AV")
    delai_paiement_jours: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    coordonnees_paiement: Mapped[str | None] = mapped_column(Text, nullable=True)     # IBAN, Mobile Money, lien de paiement…
    mentions: Mapped[str | None] = mapped_column(Text, nullable=True)                 # pied de facture
    conditions_defaut: Mapped[str | None] = mapped_column(Text, nullable=True)
    stock_negatif: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    relances_auto: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    api_key: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    # Abonnement IAPME
    plan: Mapped[str] = mapped_column(String(20), nullable=False, default="gratuit")
    plan_fin: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    essai_fin: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    utilisateurs: Mapped[list["Utilisateur"]] = relationship(back_populates="entreprise", cascade="all, delete-orphan")  # noqa: F821
