from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def aujourdhui(fuseau: str | None = None) -> date:
    """Date du jour dans le fuseau de l'entreprise (une caisse ouverte à minuit locale ne doit pas dater la vente de la veille)."""
    try:
        return datetime.now(ZoneInfo(fuseau)).date() if fuseau else datetime.now(timezone.utc).date()
    except (ZoneInfoNotFoundError, ValueError, KeyError):
        return datetime.now(timezone.utc).date()
