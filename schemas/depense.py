from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from models.document import Typedoc
from .base import Montant, SchemaBase


class DepenseIn(BaseModel):
    fournisseur_id: int | None = None
    fournisseur_nom: str | None = Field(default=None, max_length=150)
    date_depense: date | None = None
    categorie: str = "autres"
    description: str | None = None
    devise: str | None = Field(default=None, min_length=3, max_length=3)
    montant_ht: Decimal = Field(default=Decimal("0"), ge=0)
    montant_tva: Decimal = Field(default=Decimal("0"), ge=0)
    montant_ttc: Decimal = Field(default=Decimal("0"), ge=0)
    mode_paiement: str | None = None
    statut: str = Field(default="payee", pattern="^(payee|a_payer)$")
    reference: str | None = Field(default=None, max_length=80)


class DepenseOut(SchemaBase):
    id: int
    fournisseur_id: int | None
    fournisseur_nom: str | None
    date_depense: date
    categorie: str
    description: str | None
    devise: str
    montant_ht: Montant
    montant_tva: Montant
    montant_ttc: Montant
    mode_paiement: str | None
    statut: str
    reference: str | None
    document_id: int | None
    source: str
    confiance: float | None


class DocumentOut(SchemaBase):
    id: int
    nom: str
    type_document: Typedoc
    format: str
    taille: int
    pages: int
    moteur_ocr: str | None
    confiance: float | None
    donnees_extraites: dict | None
    ia_utilisee: bool
    tokens_ia: int
    statut_traitement: str
    erreur: str | None
    created_at: datetime
    deja_traite: bool = False        # même fichier déjà analysé : résultat servi depuis le cache, 0 coût
