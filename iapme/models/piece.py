from datetime import date, datetime
from decimal import Decimal
from enum import Enum

from sqlalchemy import Date, DateTime, Enum as SAEnum, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.database import Base
from ._commun import Horodatage, maintenant


class TypePiece(str, Enum):
    DEVIS = "devis"
    FACTURE = "facture"
    AVOIR = "avoir"


class StatutPiece(str, Enum):
    BROUILLON = "brouillon"
    EMIS = "emis"          # envoyé / émis, en attente
    ACCEPTE = "accepte"    # devis accepté
    REFUSE = "refuse"      # devis refusé
    PARTIEL = "partiel"    # facture partiellement payée
    PAYE = "paye"
    ANNULE = "annule"


class ModePaiement(str, Enum):
    ESPECES = "especes"
    CARTE = "carte"
    VIREMENT = "virement"
    MOBILE_MONEY = "mobile_money"
    CHEQUE = "cheque"
    AUTRE = "autre"


class Piece(Horodatage, Base):
    """Devis, facture ou avoir (même structure, workflow différent)."""
    __tablename__ = "pieces"
    __table_args__ = (
        UniqueConstraint("entreprise_id", "numero", name="uq_piece_numero"),
        UniqueConstraint("entreprise_id", "cle_idempotence", name="uq_piece_idempotence"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    entreprise_id: Mapped[int] = mapped_column(ForeignKey("entreprises.id", ondelete="CASCADE"), nullable=False, index=True)
    type_piece: Mapped[TypePiece] = mapped_column(SAEnum(TypePiece, name="type_piece"), nullable=False, index=True)
    numero: Mapped[str | None] = mapped_column(String(50), nullable=True)
    statut: Mapped[StatutPiece] = mapped_column(SAEnum(StatutPiece, name="statut_piece"), default=StatutPiece.BROUILLON, nullable=False, index=True)
    client_id: Mapped[int | None] = mapped_column(ForeignKey("clients.id", ondelete="SET NULL"), nullable=True, index=True)
    client_nom: Mapped[str | None] = mapped_column(String(150), nullable=True)      # instantané (client de passage inclus)
    devise: Mapped[str] = mapped_column(String(3), nullable=False, default="EUR")
    taux_change: Mapped[Decimal] = mapped_column(Numeric(18, 8), nullable=False, default=Decimal("1"))  # 1 devise pièce = X devise entreprise
    sous_total: Mapped[Decimal] = mapped_column(Numeric(16, 4), nullable=False, default=Decimal("0"))   # HT
    total_tva: Mapped[Decimal] = mapped_column(Numeric(16, 4), nullable=False, default=Decimal("0"))
    total: Mapped[Decimal] = mapped_column(Numeric(16, 4), nullable=False, default=Decimal("0"))        # TTC
    montant_paye: Mapped[Decimal] = mapped_column(Numeric(16, 4), nullable=False, default=Decimal("0"))
    date_emission: Mapped[date] = mapped_column(Date, nullable=False)
    date_echeance: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    conditions: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_piece_id: Mapped[int | None] = mapped_column(ForeignKey("pieces.id", ondelete="SET NULL"), nullable=True)
    canal: Mapped[str] = mapped_column(String(20), nullable=False, default="web")      # web | caisse | hors_ligne
    jeton_public: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True, index=True)
    cle_idempotence: Mapped[str | None] = mapped_column(String(64), nullable=True)
    nb_relances: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    derniere_relance: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cree_par: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id", ondelete="SET NULL"), nullable=True)
    entrepot_id: Mapped[int | None] = mapped_column(ForeignKey("entrepots.id", ondelete="SET NULL"), nullable=True)    # point de vente / entrepôt débité

    lignes: Mapped[list["LignePiece"]] = relationship(back_populates="piece", cascade="all, delete-orphan", order_by="LignePiece.position")
    encaissements: Mapped[list["Encaissement"]] = relationship(back_populates="piece", cascade="all, delete-orphan", order_by="Encaissement.id", foreign_keys="Encaissement.piece_id")

    @property
    def solde(self) -> Decimal:
        return Decimal(self.total or 0) - Decimal(self.montant_paye or 0)

    def en_retard(self, aujourdhui: date | None = None) -> bool:
        aujourdhui = aujourdhui or maintenant().date()
        return (self.type_piece == TypePiece.FACTURE and self.statut in (StatutPiece.EMIS, StatutPiece.PARTIEL)
                and self.date_echeance is not None and self.date_echeance < aujourdhui and self.solde > 0)


class LignePiece(Base):
    __tablename__ = "lignes_piece"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    piece_id: Mapped[int] = mapped_column(ForeignKey("pieces.id", ondelete="CASCADE"), nullable=False, index=True)
    produit_id: Mapped[int | None] = mapped_column(ForeignKey("produits.id", ondelete="SET NULL"), nullable=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    designation: Mapped[str] = mapped_column(String(255), nullable=False)
    quantite: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False, default=Decimal("1"))
    unite: Mapped[str | None] = mapped_column(String(30), nullable=True)
    prix_unitaire: Mapped[Decimal] = mapped_column(Numeric(16, 4), nullable=False, default=Decimal("0"))
    remise_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("0"))
    tva_taux: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("0"))
    cout_unitaire: Mapped[Decimal] = mapped_column(Numeric(16, 4), nullable=False, default=Decimal("0"))
    total_ht: Mapped[Decimal] = mapped_column(Numeric(16, 4), nullable=False, default=Decimal("0"))
    total_tva: Mapped[Decimal] = mapped_column(Numeric(16, 4), nullable=False, default=Decimal("0"))
    total_ttc: Mapped[Decimal] = mapped_column(Numeric(16, 4), nullable=False, default=Decimal("0"))

    piece: Mapped[Piece] = relationship(back_populates="lignes")


class Encaissement(Base):
    """Règlement client (total ou partiel) rattaché à une facture."""
    __tablename__ = "encaissements"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    entreprise_id: Mapped[int] = mapped_column(ForeignKey("entreprises.id", ondelete="CASCADE"), nullable=False, index=True)
    piece_id: Mapped[int] = mapped_column(ForeignKey("pieces.id", ondelete="CASCADE"), nullable=False, index=True)
    montant: Mapped[Decimal] = mapped_column(Numeric(16, 4), nullable=False)
    mode: Mapped[ModePaiement] = mapped_column(SAEnum(ModePaiement, name="mode_paiement"), nullable=False, default=ModePaiement.ESPECES)
    reference: Mapped[str | None] = mapped_column(String(120), nullable=True)
    date_paiement: Mapped[date] = mapped_column(Date, nullable=False)
    note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    annule: Mapped[bool] = mapped_column(default=False, nullable=False)
    avoir_piece_id: Mapped[int | None] = mapped_column(ForeignKey("pieces.id", ondelete="SET NULL"), nullable=True)   # règlement par avoir (pas un encaissement réel)
    utilisateur_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant, nullable=False)

    piece: Mapped[Piece] = relationship(back_populates="encaissements", foreign_keys=[piece_id])
