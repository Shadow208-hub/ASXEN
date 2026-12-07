"""Limitation de débit en mémoire (fenêtre glissante). Pour plusieurs instances, remplacer par Redis."""
import time
from collections import defaultdict, deque

from fastapi import Request

from core.Config import settings
from core.exceptions import TooManyRequestsException

_fenetres: dict[str, deque] = defaultdict(deque)


def ip_client(request: Request) -> str:
    """IP du client. X-Forwarded-For n'est lu que si TRUSTED_PROXIES > 0, et on prend l'entrée ajoutée par NOTRE proxy
    (la N-ième en partant de la droite) : le début de la liste est fourni par le client, donc falsifiable."""
    xff = request.headers.get("x-forwarded-for")
    if settings.TRUSTED_PROXIES > 0 and xff:
        adresses = [a.strip() for a in xff.split(",") if a.strip()]
        if len(adresses) >= settings.TRUSTED_PROXIES:
            return adresses[-settings.TRUSTED_PROXIES]
    return request.client.host if request.client else "inconnu"


_ip = ip_client


def compter(cle: str, fenetre: int = 60) -> int:
    """Nombre d'évènements récents pour `cle` (sans en ajouter)."""
    now = time.monotonic()
    q = _fenetres[cle]
    while q and now - q[0] > fenetre:
        q.popleft()
    return len(q)


def noter(cle: str) -> None:
    _fenetres[cle].append(time.monotonic())


def oublier(cle: str) -> None:
    _fenetres.pop(cle, None)


def limiter(cle: str, maximum: int, fenetre: int = 60) -> None:
    now = time.monotonic()
    q = _fenetres[cle]
    while q and now - q[0] > fenetre:
        q.popleft()
    if len(q) >= maximum:
        raise TooManyRequestsException()
    q.append(now)


def limite_auth(request: Request) -> None:
    limiter(f"auth:{_ip(request)}", settings.RATE_LIMIT_AUTH_PER_MINUTE)


def limite_api(request: Request) -> None:
    limiter(f"api:{_ip(request)}", settings.RATE_LIMIT_API_PER_MINUTE)


def reinitialiser() -> None:
    _fenetres.clear()
