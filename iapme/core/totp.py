"""Double authentification (TOTP, RFC 6238) et codes de secours — sans dépendance externe hormis `cryptography` (Fernet) pour chiffrer le secret au repos."""
import base64
import hashlib
import hmac
import json
import secrets
import struct
import time
from urllib.parse import quote

from cryptography.fernet import Fernet, InvalidToken

from core.Config import settings

PAS, CHIFFRES, FENETRE = 30, 6, 1          # codes de 6 chiffres, renouvelés toutes les 30 s, ±1 pas toléré (horloge du téléphone)
_ALPHABET_SECOURS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"      # sans 0/O/1/I/L : lisible à la main


def _fernet() -> Fernet:
    cle = hashlib.sha256(b"iapme-totp-v1|" + settings.SECRET_KEY.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(cle))


def chiffrer(secret: str) -> str:
    return _fernet().encrypt(secret.encode()).decode()


def dechiffrer(valeur: str) -> str | None:
    try:
        return _fernet().decrypt(valeur.encode()).decode()
    except (InvalidToken, ValueError):
        return None             # SECRET_KEY modifiée : le secret est illisible (l'appelant refuse la connexion plutôt que de désactiver la 2FA)


def nouveau_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")      # 160 bits, 32 caractères base32


def code_pour(secret: str, pas: int) -> str:
    cle = base64.b32decode(secret + "=" * (-len(secret) % 8), casefold=True)
    h = hmac.new(cle, struct.pack(">Q", pas), hashlib.sha1).digest()
    o = h[-1] & 0x0F
    return str((struct.unpack(">I", h[o:o + 4])[0] & 0x7FFFFFFF) % 10 ** CHIFFRES).zfill(CHIFFRES)


def pas_courant(maintenant: float | None = None) -> int:
    return int((maintenant if maintenant is not None else time.time()) // PAS)


def verifier(secret: str, code: str, dernier_pas: int | None = None, maintenant: float | None = None) -> int | None:
    """Renvoie le pas validé (à mémoriser pour interdire le rejeu) ou None."""
    code = "".join(c for c in code if c.isdigit())
    if len(code) != CHIFFRES:
        return None
    courant = pas_courant(maintenant)
    for pas in range(courant - FENETRE, courant + FENETRE + 1):
        if dernier_pas is not None and pas <= dernier_pas:
            continue
        if hmac.compare_digest(code_pour(secret, pas), code):
            return pas
    return None


def uri(secret: str, email: str, emetteur: str = "IAPME") -> str:
    return f"otpauth://totp/{quote(emetteur)}:{quote(email)}?secret={secret}&issuer={quote(emetteur)}&algorithm=SHA1&digits={CHIFFRES}&period={PAS}"


# --- codes de secours (à usage unique) ------------------------------------------------------------------------------
def _empreinte(code: str) -> str:
    norme = "".join(c for c in code.upper() if c.isalnum())
    return hmac.new(settings.SECRET_KEY.encode(), b"secours|" + norme.encode(), hashlib.sha256).hexdigest()


def generer_codes_secours(n: int = 8) -> tuple[list[str], str]:
    """(codes à montrer UNE fois, JSON des empreintes à stocker)."""
    codes = ["".join(secrets.choice(_ALPHABET_SECOURS) for _ in range(8)) for _ in range(n)]
    return [f"{c[:4]}-{c[4:]}" for c in codes], json.dumps([_empreinte(c) for c in codes])


def consommer_code_secours(stockes: str | None, saisi: str) -> str | None:
    """Renvoie le nouveau JSON (code retiré) si `saisi` est un code de secours valide, sinon None."""
    try:
        liste = json.loads(stockes or "[]")
    except ValueError:
        return None
    cible = _empreinte(saisi)
    for emp in liste:
        if hmac.compare_digest(emp, cible):
            liste.remove(emp)
            return json.dumps(liste)
    return None


def nombre_codes_secours(stockes: str | None) -> int:
    try:
        return len(json.loads(stockes or "[]"))
    except ValueError:
        return 0
