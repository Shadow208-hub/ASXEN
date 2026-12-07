"""Module Agriculture : exploitations → parcelles → cultures (par saison) → opérations et récoltes (lots traçables).
Les montants sont exprimés dans la devise de l'entreprise."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base
from ._commun import Horodatage, maintenant

TYPES_OPERATION = ("semis", "fertilisation", "traitement", "irrigation", "desherbage", "main_oeuvre", "entretien", "autre")
STATUTS_CULTURE = ("planifiee", "en_cours", "recoltee", "abandonnee")


class Exploitation(Horodatage, Base):
    __tablename__ = "exploitations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    entreprise_id: Mapped[int] = mapped_column(ForeignKey("entreprises.id", ondelete="CASCADE"), nullable=False, index=True)
    nom: Mapped[str] = mapped_column(String(150), nullable=False)
    localisation: Mapped[str | None] = mapped_column(String(255), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Parcelle(Horodatage, Base):
    __tablename__ = "parcelles"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    entreprise_id: Mapped[int] = mapped_column(ForeignKey("entreprises.id", ondelete="CASCADE"), nullable=False, index=True)
    exploitation_id: Mapped[int] = mapped_column(ForeignKey("exploitations.id", ondelete="CASCADE"), nullable=False, index=True)
    nom: Mapped[str] = mapped_column(String(150), nullable=False)
    superficie_ha: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False, default=Decimal("0"))
    type_sol: Mapped[str | None] = mapped_column(String(80), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class SaisonAgricole(Base):
    __tablename__ = "saisons_agricoles"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    entreprise_id: Mapped[int] = mapped_column(ForeignKey("entreprises.id", ondelete="CASCADE"), nullable=False, index=True)
    nom: Mapped[str] = mapped_column(String(100), nullable=False)
    date_debut: Mapped[date] = mapped_column(Date, nullable=False)
    date_fin: Mapped[date | None] = mapped_column(Date, nullable=True)
    cloturee: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class Culture(Horodatage, Base):
    __tablename__ = "cultures"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    entreprise_id: Mapped[int] = mapped_column(ForeignKey("entreprises.id", ondelete="CASCADE"), nullable=False, index=True)
    parcelle_id: Mapped[int] = mapped_column(ForeignKey("parcelles.id", ondelete="CASCADE"), nullable=False, index=True)
    saison_id: Mapped[int | None] = mapped_column(ForeignKey("saisons_agricoles.id", ondelete="SET NULL"), nullable=True, index=True)
    nom: Mapped[str] = mapped_column(String(120), nullable=False)                       # ex. Maïs, Cacao, Tomate
    variete: Mapped[str | None] = mapped_column(String(120), nullable=True)
    produit_id: Mapped[int | None] = mapped_column(ForeignKey("produits.id", ondelete="SET NULL"), nullable=True)   # produit du catalogue alimenté par la récolte
    superficie_ha: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False, default=Decimal("0"))
    date_semis: Mapped[date | None] = mapped_column(Date, nullable=True)
    date_recolte_prevue: Mapped[date | None] = mapped_column(Date, nullable=True)
    rendement_prevu_ha: Mapped[Decimal | None] = mapped_column(Numeric(14, 3), nullable=True)
    statut: Mapped[str] = mapped_column(String(15), nullable=False, default="planifiee", index=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class OperationAgricole(Base):
    __tablename__ = "operations_agricoles"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    entreprise_id: Mapped[int] = mapped_column(ForeignKey("entreprises.id", ondelete="CASCADE"), nullable=False, index=True)
    culture_id: Mapped[int] = mapped_column(ForeignKey("cultures.id", ondelete="CASCADE"), nullable=False, index=True)
    type_operation: Mapped[str] = mapped_column(String(20), nullable=False, default="autre")
    date_operation: Mapped[date] = mapped_column(Date, nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    produit_id: Mapped[int | None] = mapped_column(ForeignKey("produits.id", ondelete="SET NULL"), nullable=True)   # intrant consommé (semence, engrais…)
    quantite: Mapped[Decimal | None] = mapped_column(Numeric(14, 3), nullable=True)
    entrepot_id: Mapped[int | None] = mapped_column(ForeignKey("entrepots.id", ondelete="SET NULL"), nullable=True)
    cout_intrants: Mapped[Decimal] = mapped_column(Numeric(16, 4), nullable=False, default=Decimal("0"))      # quantité × prix d'achat au moment de l'opération
    cout_autres: Mapped[Decimal] = mapped_column(Numeric(16, 4), nullable=False, default=Decimal("0"))        # main-d'œuvre, carburant, location…
    cree_par: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant, nullable=False)


class Recolte(Base):
    __tablename__ = "recoltes"
    __table_args__ = (UniqueConstraint("entreprise_id", "lot", name="uq_recolte_lot"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    entreprise_id: Mapped[int] = mapped_column(ForeignKey("entreprises.id", ondelete="CASCADE"), nullable=False, index=True)
    culture_id: Mapped[int] = mapped_column(ForeignKey("cultures.id", ondelete="CASCADE"), nullable=False, index=True)
    lot: Mapped[str] = mapped_column(String(40), nullable=False)
    date_recolte: Mapped[date] = mapped_column(Date, nullable=False)
    quantite: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)                                    # récolte brute
    perte: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False, default=Decimal("0"))                  # tri, transport, séchage…
    unite: Mapped[str | None] = mapped_column(String(30), nullable=True)
    qualite: Mapped[str | None] = mapped_column(String(60), nullable=True)
    entrepot_id: Mapped[int | None] = mapped_column(ForeignKey("entrepots.id", ondelete="SET NULL"), nullable=True)
    stocke: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)                                   # la quantité nette est entrée en stock
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)
    cree_par: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant, nullable=False)
