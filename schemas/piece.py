from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field, computed_field

from models.piece import ModePaiement, StatutPiece, TypePiece
from .base import Montant, SchemaBase


class LigneIn(BaseModel):
    produit_id: int | None = None
    designation: str | None = Field(default=None, max_length=255)
    quantite: Decimal = Field(default=Decimal("1"), gt=0, le=Decimal("1000000"))
    unite: str | None = Field(default=None, max_length=30)
    prix_unitaire: Decimal | None = Field(default=None, ge=0)
    remise_pct: Decimal = Field(default=Decimal("0"), ge=0, le=100)
    tva_taux: Decimal | None = Field(default=None, ge=0, le=100)


class PieceIn(BaseModel):
    type_piece: TypePiece = TypePiece.FACTURE
    client_id: int | None = None
    client_nom: str | None = Field(default=None, max_length=150)
    devise: str | None = Field(default=None, min_length=3, max_length=3)
    date_emission: date | None = None
    date_echeance: date | None = None
    notes: str | None = None
    conditions: str | None = None
    lignes: list[LigneIn] = Field(default_factory=list, max_length=300)
    emettre: bool = False
    entrepot_id: int | None = None          # point de vente / entrepôt dont le stock est débité


class PieceUpdate(BaseModel):
    client_id: int | None = None
    client_nom: str | None = None
    devise: str | None = Field(default=None, min_length=3, max_length=3)
    date_emission: date | None = None
    date_echeance: date | None = None
    notes: str | None = None
    conditions: str | None = None
    lignes: list[LigneIn] | None = None


class EncaissementIn(BaseModel):
    montant: Decimal = Field(gt=0)
    mode: ModePaiement = ModePaiement.ESPECES
    reference: str | None = Field(default=None, max_length=120)
    date_paiement: date | None = None
    note: str | None = Field(default=None, max_length=255)


class VenteRapideIn(BaseModel):
    lignes: list[LigneIn] = Field(min_length=1, max_length=200)
    client_id: int | None = None
    client_nom: str | None = Field(default=None, max_length=150)
    paiements: list[EncaissementIn] = Field(default_factory=list)   # vide = payé en totalité en espèces
    mode: ModePaiement = ModePaiement.ESPECES                       # mode du paiement implicite
    a_credit: bool = False                                          # vente entièrement à crédit : aucun paiement implicite (client obligatoire)
    cle_idempotence: str | None = Field(default=None, max_length=64)
    date_emission: date | None = None    # vente saisie hors ligne : date réelle de la vente
    notes: str | None = None
    entrepot_id: int | None = None


class LigneOut(SchemaBase):
    id: int
    produit_id: int | None
    designation: str
    quantite: Montant
    unite: str | None
    prix_unitaire: Montant
    remise_pct: Montant
    tva_taux: Montant
    total_ht: Montant
    total_tva: Montant
    total_ttc: Montant


class EncaissementOut(SchemaBase):
    id: int
    montant: Montant
    mode: ModePaiement
    reference: str | None
    date_paiement: date
    note: str | None
    annule: bool
    avoir_piece_id: int | None = None


class PieceResume(SchemaBase):
    id: int
    type_piece: TypePiece
    numero: str | None
    statut: StatutPiece
    client_id: int | None
    client_nom: str | None
    devise: str
    taux_change: Montant
    sous_total: Montant
    total_tva: Montant
    total: Montant
    montant_paye: Montant
    date_emission: date
    date_echeance: date | None
    canal: str
    nb_relances: int
    source_piece_id: int | None = None
    entrepot_id: int | None = None

    @computed_field
    @property
    def solde(self) -> float:
        return float(self.total - self.montant_paye)

    @computed_field
    @property
    def en_retard(self) -> bool:
        return (self.type_piece == TypePiece.FACTURE and self.statut in (StatutPiece.EMIS, StatutPiece.PARTIEL)
                and self.date_echeance is not None and self.date_echeance < date.today() and self.total - self.montant_paye > 0)


class PieceOut(PieceResume):
    notes: str | None
    conditions: str | None
    jeton_public: str | None
    lignes: list[LigneOut]
    encaissements: list[EncaissementOut]
    derniere_relance: datetime | None = None
