from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field

from schemas.piece import LigneIn


class CommandeIn(BaseModel):
    sens: str = Field(pattern="^(client|fournisseur)$")
    client_id: int | None = None
    fournisseur_id: int | None = None
    tiers_nom: str | None = Field(default=None, max_length=150)
    devise: str | None = Field(default=None, min_length=3, max_length=3)
    date_commande: date | None = None
    date_prevue: date | None = None
    entrepot_id: int | None = None
    notes: str | None = None
    lignes: list[LigneIn] = Field(min_length=1, max_length=300)
    confirmer: bool = False


class CommandeUpdate(BaseModel):
    client_id: int | None = None
    fournisseur_id: int | None = None
    tiers_nom: str | None = Field(default=None, max_length=150)
    devise: str | None = Field(default=None, min_length=3, max_length=3)
    date_commande: date | None = None
    date_prevue: date | None = None
    entrepot_id: int | None = None
    notes: str | None = None
    lignes: list[LigneIn] | None = Field(default=None, min_length=1, max_length=300)


class LigneReception(BaseModel):
    ligne_id: int
    quantite: Decimal = Field(gt=0, le=Decimal("1000000"))


class ReceptionIn(BaseModel):
    lignes: list[LigneReception] | None = None        # vide = tout le reste à recevoir
    entrepot_id: int | None = None
    maj_prix_achat: bool = True
    note: str | None = Field(default=None, max_length=200)


class FacturationIn(BaseModel):
    emettre: bool = True
