from decimal import Decimal

from pydantic import BaseModel, Field

from models.produit import Typeproduit
from .base import Montant, SchemaBase


class ProduitBase(BaseModel):
    nom: str = Field(min_length=1, max_length=150)
    description: str | None = None
    reference: str | None = Field(default=None, max_length=100)
    code_barres: str | None = Field(default=None, max_length=64)
    categorie: str | None = Field(default=None, max_length=80)
    type_produit: Typeproduit = Typeproduit.PRODUIT
    prix_vente: Decimal = Field(default=Decimal("0"), ge=0)
    prix_achat: Decimal = Field(default=Decimal("0"), ge=0)
    tva: Decimal | None = Field(default=None, ge=0, le=100)
    unite: str | None = Field(default=None, max_length=30)
    suivi_stock: bool = True
    seuil_alerte: Decimal = Field(default=Decimal("0"), ge=0)


class ProduitCreate(ProduitBase):
    stock_initial: Decimal = Field(default=Decimal("0"), ge=0)


class ProduitUpdate(BaseModel):
    nom: str | None = Field(default=None, min_length=1, max_length=150)
    description: str | None = None
    reference: str | None = None
    code_barres: str | None = None
    categorie: str | None = None
    type_produit: Typeproduit | None = None
    prix_vente: Decimal | None = Field(default=None, ge=0)
    prix_achat: Decimal | None = Field(default=None, ge=0)
    tva: Decimal | None = Field(default=None, ge=0, le=100)
    unite: str | None = None
    suivi_stock: bool | None = None
    seuil_alerte: Decimal | None = Field(default=None, ge=0)
    is_active: bool | None = None


class ProduitOut(SchemaBase, ProduitBase):
    id: int
    stock: Montant
    is_active: bool
    stock_bas: bool
    prix_vente: Montant
    prix_achat: Montant
    seuil_alerte: Montant


class AjustementStock(BaseModel):
    delta: Decimal | None = None            # variation (+/−)
    nouveau_stock: Decimal | None = None    # ou inventaire : valeur comptée
    motif: str = "ajustement"
    note: str | None = Field(default=None, max_length=255)
