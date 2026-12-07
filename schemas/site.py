from decimal import Decimal

from pydantic import BaseModel, Field


class EtablissementIn(BaseModel):
    nom: str = Field(min_length=1, max_length=150)
    type_etablissement: str = "agence"
    adresse: str | None = Field(default=None, max_length=255)
    ville: str | None = Field(default=None, max_length=100)
    telephone: str | None = Field(default=None, max_length=30)


class EtablissementUpdate(BaseModel):
    nom: str | None = Field(default=None, min_length=1, max_length=150)
    type_etablissement: str | None = None
    adresse: str | None = None
    ville: str | None = None
    telephone: str | None = None


class EntrepotIn(BaseModel):
    nom: str = Field(min_length=1, max_length=150)
    etablissement_id: int | None = None
    adresse: str | None = Field(default=None, max_length=255)


class EntrepotUpdate(BaseModel):
    nom: str | None = Field(default=None, min_length=1, max_length=150)
    etablissement_id: int | None = None
    adresse: str | None = None


class TransfertIn(BaseModel):
    produit_id: int
    depuis_entrepot_id: int
    vers_entrepot_id: int
    quantite: Decimal = Field(gt=0, le=Decimal("1000000"))
    note: str | None = Field(default=None, max_length=255)
