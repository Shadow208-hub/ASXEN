from datetime import date
from decimal import Decimal

from sqlalchemy import Date, Float, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base
from ._commun import Horodatage

CATEGORIES_DEPENSES = ["achats", "loyer", "energie", "telecom", "transport", "carburant", "restauration", "fournitures",
                       "salaires", "marketing", "services", "taxes", "equipement", "autres"]


class Depense(Horodatage, Base):
    __tablename__ = "depenses"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    entreprise_id: Mapped[int] = mapped_column(ForeignKey("entreprises.id", ondelete="CASCADE"), nullable=False, index=True)
    fournisseur_id: Mapped[int | None] = mapped_column(ForeignKey("fournisseurs.id", ondelete="SET NULL"), nullable=True)
    fournisseur_nom: Mapped[str | None] = mapped_column(String(150), nullable=True)
    date_depense: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    categorie: Mapped[str] = mapped_column(String(40), nullable=False, default="autres", index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    devise: Mapped[str] = mapped_column(String(3), nullable=False, default="EUR")
    taux_change: Mapped[Decimal] = mapped_column(Numeric(18, 8), nullable=False, default=Decimal("1"))
    montant_ht: Mapped[Decimal] = mapped_column(Numeric(16, 4), nullable=False, default=Decimal("0"))
    montant_tva: Mapped[Decimal] = mapped_column(Numeric(16, 4), nullable=False, default=Decimal("0"))
    montant_ttc: Mapped[Decimal] = mapped_column(Numeric(16, 4), nullable=False, default=Decimal("0"))
    mode_paiement: Mapped[str | None] = mapped_column(String(30), nullable=True)
    statut: Mapped[str] = mapped_column(String(10), nullable=False, default="payee")       # payee | a_payer
    reference: Mapped[str | None] = mapped_column(String(80), nullable=True)
    document_id: Mapped[int | None] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)
    source: Mapped[str] = mapped_column(String(12), nullable=False, default="manuelle")    # manuelle | ocr | ocr+ia
    confiance: Mapped[float | None] = mapped_column(Float, nullable=True)
    cree_par: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id", ondelete="SET NULL"), nullable=True)
