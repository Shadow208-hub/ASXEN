"""Commandes clients (à livrer/facturer) et commandes fournisseurs (à recevoir en stock)."""
from datetime import date
from decimal import Decimal

from sqlalchemy import Date, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.database import Base
from ._commun import Horodatage

STATUTS_COMMANDE = ("brouillon", "confirmee", "partielle", "terminee", "annulee")


class Commande(Horodatage, Base):
    __tablename__ = "commandes"
    __table_args__ = (UniqueConstraint("entreprise_id", "numero", name="uq_commande_numero"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    entreprise_id: Mapped[int] = mapped_column(ForeignKey("entreprises.id", ondelete="CASCADE"), nullable=False, index=True)
    sens: Mapped[str] = mapped_column(String(12), nullable=False, index=True)            # client | fournisseur
    numero: Mapped[str] = mapped_column(String(50), nullable=False)
    statut: Mapped[str] = mapped_column(String(15), nullable=False, default="brouillon", index=True)
    client_id: Mapped[int | None] = mapped_column(ForeignKey("clients.id", ondelete="SET NULL"), nullable=True, index=True)
    fournisseur_id: Mapped[int | None] = mapped_column(ForeignKey("fournisseurs.id", ondelete="SET NULL"), nullable=True, index=True)
    tiers_nom: Mapped[str | None] = mapped_column(String(150), nullable=True)
    devise: Mapped[str] = mapped_column(String(3), nullable=False, default="EUR")
    taux_change: Mapped[Decimal] = mapped_column(Numeric(18, 8), nullable=False, default=Decimal("1"))
    sous_total: Mapped[Decimal] = mapped_column(Numeric(16, 4), nullable=False, default=Decimal("0"))
    total_tva: Mapped[Decimal] = mapped_column(Numeric(16, 4), nullable=False, default=Decimal("0"))
    total: Mapped[Decimal] = mapped_column(Numeric(16, 4), nullable=False, default=Decimal("0"))
    date_commande: Mapped[date] = mapped_column(Date, nullable=False)
    date_prevue: Mapped[date | None] = mapped_column(Date, nullable=True)
    entrepot_id: Mapped[int | None] = mapped_column(ForeignKey("entrepots.id", ondelete="SET NULL"), nullable=True)
    piece_id: Mapped[int | None] = mapped_column(ForeignKey("pieces.id", ondelete="SET NULL"), nullable=True)   # facture issue d'une commande client
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    cree_par: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id", ondelete="SET NULL"), nullable=True)

    lignes: Mapped[list["LigneCommande"]] = relationship(back_populates="commande", cascade="all, delete-orphan", order_by="LigneCommande.position")


class LigneCommande(Base):
    __tablename__ = "lignes_commande"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    commande_id: Mapped[int] = mapped_column(ForeignKey("commandes.id", ondelete="CASCADE"), nullable=False, index=True)
    produit_id: Mapped[int | None] = mapped_column(ForeignKey("produits.id", ondelete="SET NULL"), nullable=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    designation: Mapped[str] = mapped_column(String(255), nullable=False)
    quantite: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False, default=Decimal("1"))
    quantite_traitee: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False, default=Decimal("0"))     # reçue (fournisseur) ou facturée (client)
    unite: Mapped[str | None] = mapped_column(String(30), nullable=True)
    prix_unitaire: Mapped[Decimal] = mapped_column(Numeric(16, 4), nullable=False, default=Decimal("0"))
    remise_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("0"))
    tva_taux: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("0"))
    total_ht: Mapped[Decimal] = mapped_column(Numeric(16, 4), nullable=False, default=Decimal("0"))
    total_tva: Mapped[Decimal] = mapped_column(Numeric(16, 4), nullable=False, default=Decimal("0"))
    total_ttc: Mapped[Decimal] = mapped_column(Numeric(16, 4), nullable=False, default=Decimal("0"))

    commande: Mapped[Commande] = relationship(back_populates="lignes")
