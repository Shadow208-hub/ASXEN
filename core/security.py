"""Mots de passe (bcrypt), jetons signés (JWT), aléatoire cryptographique, HMAC."""
import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from core.Config import settings
from core.mot_de_passe import criteres_manquants


class SecurityManager:
    # --- mots de passe ---------------------------------------------------
    @staticmethod
    def _prehash(password: str) -> bytes:
        # Pré-hachage SHA-256 : contourne la limite de 72 octets de bcrypt sans tronquer silencieusement.
        return base64.b64encode(hashlib.sha256(password.encode("utf-8")).digest())

    def hasher(self, password: str) -> str:
        return bcrypt.hashpw(self._prehash(password), bcrypt.gensalt(rounds=12)).decode()

    def verify_password(self, password: str, hashed_password: str) -> bool:
        try:
            return bcrypt.checkpw(self._prehash(password), hashed_password.encode())
        except ValueError:
            return False

    def password_is_strong(self, password: str, email: str = "", noms: tuple[str, ...] | list[str] = ()) -> bool:
        """Politique IAPME : 8 à 16 caractères, minuscule + majuscule + chiffre + symbole, ni courant ni personnel (voir core/mot_de_passe.py)."""
        return not criteres_manquants(password, email=email, noms=noms)

    # --- jetons ----------------------------------------------------------
    def creer_jeton(self, sujet: str, objet: str = "access", minutes: int | None = None, **extra) -> str:
        now = datetime.now(timezone.utc)
        payload = {"sub": str(sujet), "typ": objet, "iat": now,
                   "exp": now + timedelta(minutes=minutes or settings.ACCES_TOKEN_EXPIRE_MINUTES), **extra}
        return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)

    def lire_jeton(self, token: str, objet: str = "access") -> dict | None:
        try:
            data = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        except jwt.PyJWTError:
            return None
        return data if data.get("typ") == objet else None

    # --- aléatoire -------------------------------------------------------
    def generate_api_key(self, length: int = 40) -> str:
        return secrets.token_urlsafe(length)[:length]

    def generate_verification_token(self) -> str:
        return secrets.token_urlsafe(32)

    generate_reset_token = generate_verification_token

    def generate_temporary_password(self, length: int = 14) -> str:
        length = max(8, min(16, length))
        alphabet = "abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789!@#$%&*?+-="       # sans caractères ambigus (0 O 1 l I)
        while True:
            mdp = "".join(secrets.choice(alphabet) for _ in range(length))
            if self.password_is_strong(mdp):
                return mdp

    def random_filename(self, extension: str) -> str:
        return f"{secrets.token_hex(16)}.{extension.lstrip('.')}"

    def mask_api_key(self, api_key: str) -> str:
        return "*" * len(api_key) if len(api_key) <= 4 else api_key[:4] + "*" * (len(api_key) - 4)

    # --- HMAC (webhooks) -------------------------------------------------
    @staticmethod
    def hmac_sha256(secret: str, message: str | bytes) -> str:
        data = message.encode() if isinstance(message, str) else message
        return hmac.new(secret.encode(), data, hashlib.sha256).hexdigest()

    @staticmethod
    def egal(a: str, b: str) -> bool:
        return hmac.compare_digest(a.encode(), b.encode())


security = SecurityManager()
