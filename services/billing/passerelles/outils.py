"""Briques communes aux passerelles : signature des URL de notification, cache de jeton OAuth, numéros de téléphone."""
import hashlib
import hmac
import re
import threading
import time

from core.Config import settings
from .base import ErreurPasserelle


def _signer(code: str, reference: str) -> str:
    return hmac.new(settings.SECRET_KEY.encode(), f"notification|{code}|{reference}".encode(), hashlib.sha256).hexdigest()[:40]


def url_notification(code: str, reference: str) -> str:
    """URL que le prestataire appellera : `ref` + `sig` (HMAC de la référence). Sans cette signature, la notification est rejetée."""
    return f"{settings.PUBLIC_URL.rstrip('/')}/api/v1/billing/webhooks/{code}?ref={reference}&sig={_signer(code, reference)}"


def signature_valide(code: str, reference: str, sig: str) -> bool:
    return bool(reference and sig) and hmac.compare_digest(_signer(code, reference), sig)


class CacheJeton:
    """Jeton d'accès OAuth gardé en mémoire jusqu'à 60 s avant son expiration (un seul appel d'authentification par heure environ)."""

    def __init__(self) -> None:
        self._verrou, self._jeton, self._expire = threading.Lock(), None, 0.0

    def obtenir(self, fabrique) -> str:
        with self._verrou:
            if self._jeton is None or time.monotonic() >= self._expire:
                jeton, duree = fabrique()
                self._jeton, self._expire = jeton, time.monotonic() + max(30, int(duree) - 60)
            return self._jeton

    def oublier(self) -> None:
        with self._verrou:
            self._jeton, self._expire = None, 0.0


def msisdn(numero: str | None, indicatif_defaut: str = "237") -> str:
    """Numéro au format international sans « + » (E.164). Un numéro local camerounais à 9 chiffres (6xxxxxxxx) reçoit l'indicatif 237."""
    brut = (numero or "").strip()
    chiffres = re.sub(r"\D", "", brut)
    if chiffres.startswith("00"):
        chiffres = chiffres[2:]
    elif not brut.startswith("+") and len(chiffres) == 9 and chiffres.startswith("6"):
        chiffres = indicatif_defaut + chiffres
    if not 10 <= len(chiffres) <= 15:
        raise ErreurPasserelle("Numéro de téléphone invalide : saisissez-le avec l'indicatif du pays (ex. +237 6 70 00 00 00).")
    return chiffres


def appeler(prestataire: str, methode: str, url: str, **kw):
    """Appel HTTP vers un prestataire : toute panne réseau ou réponse 5xx devient ErreurPasserelle ; les 4xx sont rendus à l'appelant pour qu'il les interprète."""
    import logging

    import httpx
    kw.setdefault("timeout", 20)
    try:
        r = getattr(httpx, methode)(url, **kw)
    except httpx.HTTPError as exc:
        raise ErreurPasserelle(f"{prestataire} est injoignable. Réessayez dans un instant.") from exc
    if r.status_code >= 500:
        logging.getLogger("iapme.billing").warning("%s : HTTP %s %s", prestataire, r.status_code, r.text[:300])
        raise ErreurPasserelle(f"{prestataire} est momentanément indisponible. Réessayez dans un instant.")
    return r


def json_de(prestataire: str, r) -> dict:
    try:
        j = r.json()
    except ValueError as exc:
        raise ErreurPasserelle(f"Réponse illisible de {prestataire}.") from exc
    return j if isinstance(j, dict) else {}
