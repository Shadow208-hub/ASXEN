from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from core.security import security
from models.utilisateur import Utilisateur


class AuthManager:
    """Création / lecture des jetons d'accès."""

    def create_token(self, user_id: int, role: str | None = None, version: int = 0) -> str:
        extra = {"role": str(getattr(role, "value", role))} if role is not None else {}
        return security.creer_jeton(str(user_id), "access", v=int(version or 0), **extra)

    def decode_token(self, token: str) -> dict:
        data = security.lire_jeton(token, "access")
        if data is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session invalide ou expirée", headers={"WWW-Authenticate": "Bearer"})
        return data

    def get_user_id_from_token(self, token: str) -> int:
        try:
            return int(self.decode_token(token)["sub"])
        except (KeyError, TypeError, ValueError) as exc:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Jeton invalide", headers={"WWW-Authenticate": "Bearer"}) from exc

    def utilisateur_du_jeton(self, token: str, db: Session) -> Utilisateur:
        """Utilisateur actif dont la « version de session » correspond à celle du jeton (changer le mot de passe ou « se déconnecter partout » invalide les anciens jetons)."""
        data = self.decode_token(token)
        try:
            user = db.get(Utilisateur, int(data["sub"]))
            version_jeton = int(data.get("v", 0))
        except (KeyError, TypeError, ValueError) as exc:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Jeton invalide", headers={"WWW-Authenticate": "Bearer"}) from exc
        if user is None or not user.is_active:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Utilisateur introuvable ou inactif", headers={"WWW-Authenticate": "Bearer"})
        if version_jeton != int(user.version_session or 0):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session invalide ou expirée", headers={"WWW-Authenticate": "Bearer"})
        return user

    get_user_token = get_user_id_from_token

    def current_user(self, token: str, db: Session) -> Utilisateur:
        return self.utilisateur_du_jeton(token, db)
