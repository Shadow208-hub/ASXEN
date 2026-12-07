from datetime import datetime
from decimal import Decimal
from enum import Enum

from sqlalchemy import DateTime, Enum as SAEnum, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base
from ._commun import maintenant


class MotifStock(str, Enum):
    INITIAL = "initial"
    ACHAT = "achat"
    VENTE = "vente"
    RETOUR = "retour"
    AJUSTEMENT = "ajustement"
    INVENTAIRE = "inventaire"
    ANNULATION = "annulation"


class MouvementStock(Base):
    """Journal de stock : chaque variation est tracée (qui, quand, pourquoi)."""
    __tablename__ = "mouvements_stock"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    entreprise_id: Mapped[int] = mapped_column(ForeignKey("entreprises.id", ondelete="CASCADE"), nullable=False, index=True)
    produit_id: Mapped[int] = mapped_column(ForeignKey("produits.id", ondelete="CASCADE"), nullable=False, index=True)
    delta: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    stock_apres: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    motif: Mapped[MotifStock] = mapped_column(SAEnum(MotifStock, name="motif_stock"), nullable=False)
    piece_id: Mapped[int | None] = mapped_column(ForeignKey("pieces.id", ondelete="SET NULL"), nullable=True)
    note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    entrepot_id: Mapped[int | None] = mapped_column(ForeignKey("entrepots.id", ondelete="SET NULL"), nullable=True)
    utilisateur_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant, nullable=False)
