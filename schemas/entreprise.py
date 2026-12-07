from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from models.role import Role
from .base import Montant, SchemaBase


class EntrepriseOut(SchemaBase):
    id: int
    nom: str
    email: str
    telephone: str | None = None
    adresse: str | None = None
    ville: str | None = None
    code_postal: str | None = None
    pays: str
    devise: str
    langue: str
    fuseau: str
    secteur_activite: str | None = None
    site_web: str | None = None
    numero_fiscal: str | None = None
    tva_defaut: Montant
    prefixe_facture: str
    prefixe_devis: str
    prefixe_avoir: str
    delai_paiement_jours: int
    coordonnees_paiement: str | None = None
    mentions: str | None = None
    conditions_defaut: str | None = None
    stock_negatif: bool
    relances_auto: bool
    plan: str
    plan_fin: datetime | None = None
    essai_fin: datetime | None = None


class EntrepriseUpdate(BaseModel):
    nom: str | None = Field(default=None, min_length=2, max_length=150)
    telephone: str | None = None
    adresse: str | None = None
    ville: str | None = None
    code_postal: str | None = None
    pays: str | None = Field(default=None, min_length=2, max_length=2)
    devise: str | None = Field(default=None, min_length=3, max_length=3)
    langue: str | None = None
    fuseau: str | None = None
    secteur_activite: str | None = None
    site_web: str | None = None
    numero_fiscal: str | None = None
    tva_defaut: float | None = Field(default=None, ge=0, le=100)
    prefixe_facture: str | None = Field(default=None, max_length=10)
    prefixe_devis: str | None = Field(default=None, max_length=10)
    prefixe_avoir: str | None = Field(default=None, max_length=10)
    delai_paiement_jours: int | None = Field(default=None, ge=0, le=365)
    coordonnees_paiement: str | None = None
    mentions: str | None = None
    conditions_defaut: str | None = None
    stock_negatif: bool | None = None
    relances_auto: bool | None = None


class UtilisateurOut(SchemaBase):
    id: int
    nom: str
    prenom: str
    email: str
    telephone: str | None = None
    role: Role
    is_active: bool
    last_login: datetime | None = None
    totp_actif: bool | None = False


class UtilisateurCreate(BaseModel):
    nom: str = Field(min_length=1, max_length=100)
    prenom: str = Field(default="", max_length=100)
    email: EmailStr
    telephone: str | None = None
    role: Role = Role.EMPLOYEE
    mot_de_passe: str = Field(min_length=1, max_length=128)


class UtilisateurUpdate(BaseModel):
    nom: str | None = Field(default=None, max_length=100)
    prenom: str | None = Field(default=None, max_length=100)
    telephone: str | None = None
    role: Role | None = None
    is_active: bool | None = None
    mot_de_passe: str | None = Field(default=None, min_length=1, max_length=128)
