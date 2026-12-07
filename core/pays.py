"""Valeurs par défaut par pays : devise, TVA standard (indicative, modifiable) et langue de l'interface.

Les taux de TVA sont des suggestions de départ ; chaque entreprise les ajuste dans ses paramètres.
"""
# code ISO-3166 : (devise, tva %, langue)
PAYS = {
    # Europe
    "FR": ("EUR", 20, "fr"), "DE": ("EUR", 19, "en"), "ES": ("EUR", 21, "es"), "IT": ("EUR", 22, "en"), "PT": ("EUR", 23, "pt"),
    "BE": ("EUR", 21, "fr"), "NL": ("EUR", 21, "en"), "LU": ("EUR", 17, "fr"), "IE": ("EUR", 23, "en"), "AT": ("EUR", 20, "en"),
    "FI": ("EUR", 25.5, "en"), "GR": ("EUR", 24, "en"), "SK": ("EUR", 23, "en"), "SI": ("EUR", 22, "en"), "EE": ("EUR", 24, "en"),
    "LV": ("EUR", 21, "en"), "LT": ("EUR", 21, "en"), "CY": ("EUR", 19, "en"), "MT": ("EUR", 18, "en"), "HR": ("EUR", 25, "en"),
    "CH": ("CHF", 8.1, "fr"), "GB": ("GBP", 20, "en"), "SE": ("SEK", 25, "en"), "NO": ("NOK", 25, "en"), "DK": ("DKK", 25, "en"),
    "PL": ("PLN", 23, "en"), "CZ": ("CZK", 21, "en"), "HU": ("HUF", 27, "en"), "RO": ("RON", 21, "en"), "BG": ("BGN", 20, "en"),
    "UA": ("UAH", 20, "en"), "TR": ("TRY", 20, "en"),
    # Afrique francophone (XAF / XOF à parité fixe avec l'euro : 655,957)
    "CM": ("XAF", 19.25, "fr"), "GA": ("XAF", 18, "fr"), "CG": ("XAF", 18.9, "fr"), "TD": ("XAF", 18, "fr"), "CF": ("XAF", 19, "fr"),
    "GQ": ("XAF", 15, "fr"), "SN": ("XOF", 18, "fr"), "CI": ("XOF", 18, "fr"), "BJ": ("XOF", 18, "fr"), "TG": ("XOF", 18, "fr"),
    "BF": ("XOF", 18, "fr"), "ML": ("XOF", 18, "fr"), "NE": ("XOF", 19, "fr"), "GN": ("GNF", 18, "fr"), "CD": ("CDF", 16, "fr"),
    "MG": ("MGA", 20, "fr"), "MA": ("MAD", 20, "fr"), "DZ": ("DZD", 19, "fr"), "TN": ("TND", 19, "fr"), "RW": ("RWF", 18, "en"),
    "MU": ("MUR", 15, "en"),
    # Afrique anglophone / autres
    "NG": ("NGN", 7.5, "en"), "GH": ("GHS", 15, "en"), "KE": ("KES", 16, "en"), "UG": ("UGX", 18, "en"), "TZ": ("TZS", 18, "en"),
    "ZA": ("ZAR", 15, "en"), "ET": ("ETB", 15, "en"), "EG": ("EGP", 14, "en"),
    # Amériques
    "US": ("USD", 0, "en"), "CA": ("CAD", 5, "en"), "MX": ("MXN", 16, "es"), "BR": ("BRL", 0, "pt"), "AR": ("ARS", 21, "es"),
    "CL": ("CLP", 19, "es"), "CO": ("COP", 19, "es"), "PE": ("PEN", 18, "es"), "UY": ("UYU", 22, "es"), "PY": ("PYG", 10, "es"),
    "BO": ("BOB", 13, "es"), "DO": ("DOP", 18, "es"), "GT": ("GTQ", 12, "es"), "CR": ("CRC", 13, "es"),
    # Asie / Océanie / Moyen-Orient
    "IN": ("INR", 18, "en"), "PK": ("PKR", 18, "en"), "BD": ("BDT", 15, "en"), "LK": ("LKR", 18, "en"), "ID": ("IDR", 11, "en"),
    "MY": ("MYR", 8, "en"), "PH": ("PHP", 12, "en"), "TH": ("THB", 7, "en"), "VN": ("VND", 10, "en"), "SG": ("SGD", 9, "en"),
    "HK": ("HKD", 0, "en"), "CN": ("CNY", 13, "en"), "JP": ("JPY", 10, "en"), "KR": ("KRW", 10, "en"), "AU": ("AUD", 10, "en"),
    "NZ": ("NZD", 15, "en"), "AE": ("AED", 5, "en"), "SA": ("SAR", 15, "en"), "QA": ("QAR", 0, "en"), "KW": ("KWD", 0, "en"),
    "IL": ("ILS", 18, "en"), "KZ": ("KZT", 12, "en"),
}

PAYS_AFRIQUE = {
    "CM", "GA", "CG", "TD", "CF", "GQ", "SN", "CI", "BJ", "TG", "BF", "ML", "NE", "GN", "CD", "MG", "MA", "DZ", "TN", "RW", "MU",
    "NG", "GH", "KE", "UG", "TZ", "ZA", "ET", "EG",
}


def defauts_pays(code: str) -> dict:
    devise, tva, langue = PAYS.get((code or "").upper(), ("EUR", 0, "en"))
    return {"code": (code or "").upper(), "devise": devise, "tva": tva, "langue": langue}


def tous_les_pays() -> list[dict]:
    return [{"code": c, "devise": v[0], "tva": v[1], "langue": v[2]} for c, v in sorted(PAYS.items())]
