from pydantic import BaseModel, EmailStr, Field

from .base import Montant, SchemaBase


class ClientBase(BaseModel):
    nom: str = Field(min_length=1, max_length=150)
    contact: str | None = Field(default=None, max_length=150)
    email: EmailStr | None = None
    telephone: str | None = Field(default=None, max_length=30)
    adresse: str | None = Field(default=None, max_length=255)
    ville: str | None = Field(default=None, max_length=100)
    pays: str | None = Field(default=None, min_length=2, max_length=2)
    numero_fiscal: str | None = Field(default=None, max_length=60)
    notes: str | None = None


class ClientCreate(ClientBase):
    pass


class ClientUpdate(BaseModel):
    nom: str | None = Field(default=None, min_length=1, max_length=150)
    contact: str | None = None
    email: EmailStr | None = None
    telephone: str | None = None
    adresse: str | None = None
    ville: str | None = None
    pays: str | None = Field(default=None, min_length=2, max_length=2)
    numero_fiscal: str | None = None
    notes: str | None = None


class ClientOut(SchemaBase, ClientBase):
    id: int
    is_active: bool = True
    solde: Montant | None = None            # créances ouvertes (devise de l'entreprise)
    en_retard: Montant | None = None
    ca_total: Montant | None = None


# Fournisseurs : mêmes champs, sans contact.
class FournisseurIn(BaseModel):
    nom: str = Field(min_length=1, max_length=150)
    email: EmailStr | None = None
    telephone: str | None = None
    adresse: str | None = None
    pays: str | None = Field(default=None, min_length=2, max_length=2)
    numero_fiscal: str | None = None
    notes: str | None = None


class FournisseurOut(SchemaBase, FournisseurIn):
    id: int
