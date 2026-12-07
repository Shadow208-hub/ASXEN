from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field

HA = Field(default=Decimal("0"), ge=0, le=Decimal("1000000"))


class ExploitationIn(BaseModel):
    nom: str = Field(min_length=1, max_length=150)
    localisation: str | None = Field(default=None, max_length=255)
    notes: str | None = None


class ExploitationUpdate(BaseModel):
    nom: str | None = Field(default=None, min_length=1, max_length=150)
    localisation: str | None = None
    notes: str | None = None


class ParcelleIn(BaseModel):
    exploitation_id: int
    nom: str = Field(min_length=1, max_length=150)
    superficie_ha: Decimal = HA
    type_sol: str | None = Field(default=None, max_length=80)
    notes: str | None = None


class ParcelleUpdate(BaseModel):
    nom: str | None = Field(default=None, min_length=1, max_length=150)
    superficie_ha: Decimal | None = Field(default=None, ge=0, le=Decimal("1000000"))
    type_sol: str | None = None
    notes: str | None = None


class SaisonIn(BaseModel):
    nom: str = Field(min_length=1, max_length=100)
    date_debut: date
    date_fin: date | None = None


class SaisonUpdate(BaseModel):
    nom: str | None = Field(default=None, min_length=1, max_length=100)
    date_debut: date | None = None
    date_fin: date | None = None
    cloturee: bool | None = None


class CultureIn(BaseModel):
    parcelle_id: int
    saison_id: int | None = None
    nom: str = Field(min_length=1, max_length=120)
    variete: str | None = Field(default=None, max_length=120)
    produit_id: int | None = None
    superficie_ha: Decimal | None = Field(default=None, ge=0, le=Decimal("1000000"))     # défaut : superficie de la parcelle
    date_semis: date | None = None
    date_recolte_prevue: date | None = None
    rendement_prevu_ha: Decimal | None = Field(default=None, ge=0)
    notes: str | None = None


class CultureUpdate(BaseModel):
    saison_id: int | None = None
    nom: str | None = Field(default=None, min_length=1, max_length=120)
    variete: str | None = None
    produit_id: int | None = None
    superficie_ha: Decimal | None = Field(default=None, ge=0, le=Decimal("1000000"))
    date_semis: date | None = None
    date_recolte_prevue: date | None = None
    rendement_prevu_ha: Decimal | None = Field(default=None, ge=0)
    statut: str | None = Field(default=None, pattern="^(planifiee|en_cours|recoltee|abandonnee)$")
    notes: str | None = None


class OperationIn(BaseModel):
    type_operation: str = "autre"
    date_operation: date | None = None
    description: str | None = Field(default=None, max_length=255)
    produit_id: int | None = None                     # intrant prélevé sur le stock
    quantite: Decimal | None = Field(default=None, gt=0, le=Decimal("1000000"))
    entrepot_id: int | None = None
    cout_autres: Decimal = Field(default=Decimal("0"), ge=0)


class RecolteIn(BaseModel):
    date_recolte: date | None = None
    quantite: Decimal = Field(gt=0, le=Decimal("100000000"))
    perte: Decimal = Field(default=Decimal("0"), ge=0)
    unite: str | None = Field(default=None, max_length=30)
    qualite: str | None = Field(default=None, max_length=60)
    stocker: bool = False                             # entrée de la quantité nette dans le stock du produit lié à la culture
    entrepot_id: int | None = None
    cloturer: bool = False                            # marque la culture comme récoltée
    notes: str | None = Field(default=None, max_length=255)
