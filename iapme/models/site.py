"""Établissements (siège, agences, points de vente), entrepôts et stock par entrepôt.

Principe : `Produit.stock` reste le stock TOTAL. Seuls les entrepôts secondaires ont des lignes `StockEntrepot` ;
le stock de l'entrepôt principal est dérivé (total − somme des autres), il ne peut donc jamais diverger du total."""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base
from ._commun import Horodatage, maintenant

TYPES_ETABLISSEMENT = ("siege", "agence", "point_vente", "depot")


class Etablissement(Horodatage, Base):
    __tablename__ = "etablissements"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    entreprise_id: Mapped[int] = mapped_column(ForeignKey("entreprises.id", ondelete="CASCADE"), nullable=False, index=True)
    nom: Mapped[str] = mapped_column(String(150), nullable=False)
    type_etablissement: Mapped[str] = mapped_column(String(20), nullable=False, default="agence")
    adresse: Mapped[str | None] = mapped_column(String(255), nullable=True)
    ville: Mapped[str | None] = mapped_column(String(100), nullable=True)
    telephone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Entrepot(Horodatage, Base):
    __tablename__ = "entrepots"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    entreprise_id: Mapped[int] = mapped_column(ForeignKey("entreprises.id", ondelete="CASCADE"), nullable=False, index=True)
    nom: Mapped[str] = mapped_column(String(150), nullable=False)
    etablissement_id: Mapped[int | None] = mapped_column(ForeignKey("etablissements.id", ondelete="SET NULL"), nullable=True)
    principal: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    adresse: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class StockEntrepot(Base):
    """Quantité d'un produit dans un entrepôt SECONDAIRE."""
    __tablename__ = "stocks_entrepot"
    __table_args__ = (UniqueConstraint("entrepot_id", "produit_id", name="uq_stock_entrepot"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    entreprise_id: Mapped[int] = mapped_column(ForeignKey("entreprises.id", ondelete="CASCADE"), nullable=False, index=True)
    entrepot_id: Mapped[int] = mapped_column(ForeignKey("entrepots.id", ondelete="CASCADE"), nullable=False, index=True)
    produit_id: Mapped[int] = mapped_column(ForeignKey("produits.id", ondelete="CASCADE"), nullable=False, index=True)
    quantite: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False, default=Decimal("0"))


class TransfertStock(Base):
    __tablename__ = "transferts_stock"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    entreprise_id: Mapped[int] = mapped_column(ForeignKey("entreprises.id", ondelete="CASCADE"), nullable=False, index=True)
    produit_id: Mapped[int] = mapped_column(ForeignKey("produits.id", ondelete="CASCADE"), nullable=False, index=True)
    depuis_entrepot_id: Mapped[int] = mapped_column(ForeignKey("entrepots.id", ondelete="CASCADE"), nullable=False)
    vers_entrepot_id: Mapped[int] = mapped_column(ForeignKey("entrepots.id", ondelete="CASCADE"), nullable=False)
    quantite: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    utilisateur_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant, nullable=False)
