"""Taux de change : base EUR. Source BCE (XML public, sans clé) avec repli intégré hors ligne.

XAF et XOF sont arrimés à l'euro à parité fixe (1 EUR = 655,957) : jamais d'écart de change entre eux.
"""
import logging
import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from core.Config import settings
from core.money import d, q_taux
from models.systeme import TauxChange

log = logging.getLogger("iapme.fx")

FIXES = {"EUR": Decimal("1"), "XAF": Decimal("655.957"), "XOF": Decimal("655.957"), "KMF": Decimal("491.96775"), "BGN": Decimal("1.95583")}

# Valeurs de repli INDICATIVES (hors ligne). Elles sont remplacées par les taux BCE dès que le réseau est disponible.
REPLI = {
    "USD": "1.08", "GBP": "0.85", "CHF": "0.95", "CAD": "1.47", "AUD": "1.65", "NZD": "1.80", "JPY": "162", "CNY": "7.8", "HKD": "8.4",
    "SGD": "1.45", "KRW": "1450", "INR": "90", "IDR": "17500", "MYR": "4.8", "PHP": "62", "THB": "38", "VND": "27500", "PKR": "300",
    "BDT": "130", "LKR": "320", "AED": "3.97", "SAR": "4.05", "QAR": "3.93", "KWD": "0.33", "ILS": "3.9", "TRY": "35", "EGP": "52",
    "MAD": "10.8", "DZD": "145", "TND": "3.35", "NGN": "1650", "GHS": "16", "KES": "140", "UGX": "4000", "TZS": "2800", "ZAR": "19.5",
    "RWF": "1450", "ETB": "125", "GNF": "9300", "CDF": "3050", "MGA": "4900", "MUR": "49", "BRL": "5.8", "ARS": "1100", "CLP": "1020",
    "COP": "4500", "PEN": "4.0", "MXN": "21.5", "UYU": "44", "PYG": "8300", "BOB": "7.5", "DOP": "65", "GTQ": "8.4", "CRC": "550",
    "PLN": "4.3", "CZK": "25", "HUF": "400", "RON": "5.0", "SEK": "11.5", "NOK": "11.8", "DKK": "7.46", "UAH": "45", "RUB": "100", "KZT": "520",
}


class FxService:
    def __init__(self, db: Session):
        self.db = db
        self._cache: dict[str, Decimal] | None = None

    def _charger(self) -> dict[str, Decimal]:
        if self._cache is None:
            cache = {k: Decimal(v) for k, v in REPLI.items()}
            cache.update({t.devise: d(t.taux_par_eur) for t in self.db.execute(select(TauxChange)).scalars()})
            cache.update(FIXES)   # les parités fixes l'emportent toujours
            self._cache = cache
        return self._cache

    def taux_par_eur(self, devise: str) -> Decimal:
        t = self._charger().get(devise.upper())
        if t is None:
            raise ValueError(f"Devise non prise en charge : {devise}")
        return t

    def convertir(self, montant, de: str, vers: str) -> Decimal:
        de, vers = de.upper(), vers.upper()
        if de == vers:
            return d(montant)
        return d(montant) / self.taux_par_eur(de) * self.taux_par_eur(vers)

    def taux(self, de: str, vers: str) -> Decimal:
        """1 `de` = X `vers` (pour pièces : taux vers la devise de l'entreprise)."""
        return q_taux(self.convertir(Decimal(1), de, vers))

    def convertisseur_eur(self):
        return lambda montant_eur, devise: self.convertir(montant_eur, "EUR", devise)

    def derniere_maj(self) -> datetime | None:
        t = self.db.execute(select(TauxChange).where(TauxChange.source == "bce").limit(1)).scalar_one_or_none()
        return t.maj_le if t else None

    def doit_rafraichir(self) -> bool:
        maj = self.derniere_maj()
        if maj is None:
            return True
        if maj.tzinfo is None:
            maj = maj.replace(tzinfo=timezone.utc)
        return datetime.now(timezone.utc) - maj > timedelta(hours=settings.FX_REFRESH_HOURS)

    def rafraichir(self) -> int:
        """Télécharge les taux de la BCE ; renvoie le nombre de devises mises à jour (0 si réseau indisponible)."""
        try:
            r = httpx.get(settings.FX_URL, timeout=10, follow_redirects=True)
            r.raise_for_status()
        except Exception as exc:  # réseau coupé : on garde les derniers taux connus
            log.warning("Taux de change non rafraîchis : %s", exc)
            return 0
        trouves = re.findall(r"currency='([A-Z]{3})'\s+rate='([0-9.]+)'", r.text)
        n = 0
        maintenant = datetime.now(timezone.utc)
        for devise, taux in trouves:
            ligne = self.db.get(TauxChange, devise)
            if ligne is None:
                self.db.add(TauxChange(devise=devise, taux_par_eur=Decimal(taux), source="bce", maj_le=maintenant))
            else:
                ligne.taux_par_eur, ligne.source, ligne.maj_le = Decimal(taux), "bce", maintenant
            n += 1
        self.db.commit()
        self._cache = None
        return n
