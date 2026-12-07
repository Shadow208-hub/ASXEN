"""Montants : Decimal partout, arrondi selon les décimales ISO 4217 de la devise."""
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

DEVISES_0_DECIMALE = {"BIF", "CLP", "DJF", "GNF", "ISK", "JPY", "KMF", "KRW", "PYG", "RWF", "UGX", "VND", "VUV", "XAF", "XOF", "XPF"}
DEVISES_3_DECIMALES = {"BHD", "IQD", "JOD", "KWD", "LYD", "OMR", "TND"}

# Devises proposées à l'inscription (liste non exhaustive ; toute devise ISO 4217 reste acceptée).
DEVISES = [
    "EUR", "USD", "GBP", "CHF", "CAD", "AUD", "NZD", "JPY", "CNY", "HKD", "SGD", "KRW", "INR", "IDR", "MYR", "PHP", "THB", "VND",
    "PKR", "BDT", "LKR", "AED", "SAR", "QAR", "KWD", "ILS", "TRY", "EGP", "MAD", "DZD", "TND", "NGN", "GHS", "KES", "UGX",
    "TZS", "ZAR", "RWF", "ETB", "XAF", "XOF", "GNF", "CDF", "MGA", "MUR", "BRL", "ARS", "CLP", "COP", "PEN", "MXN", "UYU",
    "PYG", "BOB", "DOP", "GTQ", "CRC", "PLN", "CZK", "HUF", "RON", "BGN", "SEK", "NOK", "DKK", "UAH", "RUB", "KZT",
]


def decimales(devise: str) -> int:
    devise = (devise or "").upper()
    return 0 if devise in DEVISES_0_DECIMALE else 3 if devise in DEVISES_3_DECIMALES else 2


def d(valeur) -> Decimal:
    """Convertit sans passer par le flottant binaire."""
    if valeur is None or valeur == "":
        return Decimal("0")
    if isinstance(valeur, Decimal):
        return valeur
    try:
        return Decimal(str(valeur))
    except InvalidOperation:
        raise ValueError(f"Montant invalide : {valeur!r}")


def q(valeur, devise: str = "EUR") -> Decimal:
    """Arrondit à la précision de la devise (demi supérieur)."""
    pas = Decimal(1).scaleb(-decimales(devise))
    return d(valeur).quantize(pas, rounding=ROUND_HALF_UP)


def q_qte(valeur) -> Decimal:
    return d(valeur).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)


def q_taux(valeur) -> Decimal:
    return d(valeur).quantize(Decimal("0.00000001"), rounding=ROUND_HALF_UP)


def arrondi_prix_local(montant: Decimal, devise: str) -> Decimal:
    """Arrondi « commercial » d'un prix converti (ex. 2 952 XAF → 2 950 XAF)."""
    montant = d(montant)
    if decimales(devise) == 0:
        if montant >= 500:
            return (montant / 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * 100
        if montant >= 50:
            return (montant / 10).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * 10
        return montant.quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return q(montant, devise)


def formater(montant, devise: str, langue: str = "fr") -> str:
    """Format texte (PDF, e-mails). L'interface web utilise Intl.NumberFormat."""
    m = q(montant, devise)
    n = decimales(devise)
    signe = "-" if m < 0 else ""
    entier, _, frac = f"{abs(m):.{n}f}".partition(".")
    if langue in ("en",):
        sep_milliers, sep_dec = ",", "."
    elif langue in ("es", "pt"):
        sep_milliers, sep_dec = ".", ","
    else:
        sep_milliers, sep_dec = " ", ","
    groupes = []
    while entier:
        groupes.insert(0, entier[-3:])
        entier = entier[:-3]
    corps = sep_milliers.join(groupes) + (sep_dec + frac if n else "")
    return f"{signe}{corps} {devise}"
