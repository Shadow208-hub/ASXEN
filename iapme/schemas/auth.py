from pydantic import BaseModel, EmailStr, Field

from .base import SchemaBase


class ConnexionRequest(BaseModel):
    email: EmailStr
    mot_de_passe: str = Field(min_length=1, max_length=200)
    code: str | None = Field(default=None, max_length=20)         # code à 6 chiffres (2FA) ou code de secours


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class InscriptionRequest(BaseModel):
    entreprise_nom: str = Field(min_length=2, max_length=150)
    pays: str = Field(default="FR", min_length=2, max_length=2)
    devise: str | None = Field(default=None, min_length=3, max_length=3)    # défaut : devise du pays
    langue: str | None = None
    fuseau: str | None = Field(default=None, max_length=60)
    nom: str = Field(min_length=1, max_length=100)
    prenom: str = Field(default="", max_length=100)
    email: EmailStr
    telephone: str | None = Field(default=None, max_length=30)
    mot_de_passe: str = Field(min_length=1, max_length=128)
    secteur: str | None = Field(default=None, max_length=30)      # commerce | agriculture | transport | btp | services | industrie | autre


class MotDePasseOublie(BaseModel):
    email: EmailStr


class MotDePasseReinit(BaseModel):
    jeton: str
    mot_de_passe: str = Field(min_length=1, max_length=128)


class MotDePasseChange(BaseModel):
    ancien: str = Field(max_length=200)
    nouveau: str = Field(min_length=1, max_length=128)


class Code2FA(BaseModel):
    code: str = Field(min_length=6, max_length=20)


class Desactivation2FA(BaseModel):
    mot_de_passe: str = Field(max_length=200)
    code: str = Field(min_length=6, max_length=20)


class SuppressionCompte(BaseModel):
    mot_de_passe: str = Field(max_length=200)
    code: str | None = Field(None, max_length=20)          # obligatoire si la double authentification est active
    confirmer: bool = False                                  # case « je comprends que c'est définitif »
