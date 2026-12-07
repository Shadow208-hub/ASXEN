"""Numéros de téléphone : normalisation au format international (chiffres seuls, sans « + »), nécessaire à WhatsApp.
Copie JavaScript : static/js/telephone.js (mêmes indicatifs, mêmes règles — vérifiés par tests/vecteurs_tel.json)."""
import re

INDICATIFS = {
    "AE": "971", "AR": "54", "AT": "43", "AU": "61", "BD": "880", "BE": "32", "BF": "226", "BG": "359", "BJ": "229", "BO": "591", "BR": "55", "CA": "1", "CD": "243", "CF": "236",
    "CG": "242", "CH": "41", "CI": "225", "CL": "56", "CM": "237", "CN": "86", "CO": "57", "CR": "506", "CY": "357", "CZ": "420", "DE": "49", "DK": "45", "DO": "1", "DZ": "213",
    "EE": "372", "EG": "20", "ES": "34", "ET": "251", "FI": "358", "FR": "33", "GA": "241", "GB": "44", "GH": "233", "GN": "224", "GQ": "240", "GR": "30", "GT": "502", "HK": "852",
    "HR": "385", "HU": "36", "ID": "62", "IE": "353", "IL": "972", "IN": "91", "IT": "39", "JP": "81", "KE": "254", "KR": "82", "KW": "965", "KZ": "7", "LK": "94", "LT": "370",
    "LU": "352", "LV": "371", "MA": "212", "MG": "261", "ML": "223", "MT": "356", "MU": "230", "MX": "52", "MY": "60", "NE": "227", "NG": "234", "NL": "31", "NO": "47", "NZ": "64",
    "PE": "51", "PH": "63", "PK": "92", "PL": "48", "PT": "351", "PY": "595", "QA": "974", "RO": "40", "RW": "250", "SA": "966", "SE": "46", "SG": "65", "SI": "386", "SK": "421",
    "SN": "221", "TD": "235", "TG": "228", "TH": "66", "TN": "216", "TR": "90", "TZ": "255", "UA": "380", "UG": "256", "US": "1", "UY": "598", "VN": "84", "ZA": "27",
}
GARDE_ZERO = frozenset({"IT"})          # le 0 initial fait partie du numéro (lignes fixes italiennes) : il n'est pas un préfixe d'appel national


def e164(numero: str | None, pays: str | None) -> str | None:
    """« +237 6 70 00 00 00 », « 00237670000000 », « 670000000 » (pays CM) → « 237670000000 ». None si le numéro est inutilisable."""
    s = str(numero or "").strip()
    if not s:
        return None
    chiffres = re.sub(r"\D", "", s)
    international = s.startswith("+") or chiffres.startswith("00")
    if chiffres.startswith("00"):
        chiffres = chiffres[2:]
    if international:
        return chiffres if 8 <= len(chiffres) <= 15 and not chiffres.startswith("0") else None
    indicatif = INDICATIFS.get((pays or "").upper())
    if indicatif is None:
        return None
    if chiffres.startswith(indicatif) and len(chiffres) >= len(indicatif) + 8:       # déjà complet, saisi sans « + »
        res = chiffres
    else:
        if chiffres.startswith("0") and (pays or "").upper() not in GARDE_ZERO:
            chiffres = chiffres[1:]
        res = indicatif + chiffres
    return res if 8 <= len(res) <= 15 and len(res) - len(indicatif) >= 6 and re.fullmatch(r"[1-9]\d+", res) else None
