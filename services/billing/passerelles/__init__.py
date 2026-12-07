from .base import ErreurPasserelle, EvenementPaiement, Passerelle, SessionPaiement, SignatureInvalide
from .flutterwave import Flutterwave
from .mtn_momo import MtnMomo
from .orange_money import OrangeMoney
from .paypal import PayPal
from .payunit import Payunit
from .sandbox import Sandbox
from .stripe import Stripe

REGISTRE: dict[str, Passerelle] = {p.code: p for p in (Payunit(), MtnMomo(), OrangeMoney(), PayPal(), Flutterwave(), Stripe(), Sandbox())}

# Moyens de paiement affichés dans l'interface mais pas encore branchés : « Pas encore disponible ».
A_VENIR: tuple[dict, ...] = (
    {"code": "wave", "nom": "Wave", "methodes": ("mobile_money",)},
    {"code": "airtel_money", "nom": "Airtel Money", "methodes": ("mobile_money",)},
    {"code": "mpesa", "nom": "M-Pesa", "methodes": ("mobile_money",)},
    {"code": "moov_money", "nom": "Moov Money", "methodes": ("mobile_money",)},
    {"code": "cinetpay", "nom": "CinetPay", "methodes": ("mobile_money", "carte")},
    {"code": "paystack", "nom": "Paystack", "methodes": ("carte", "mobile_money")},
    {"code": "virement", "nom": "Virement bancaire", "methodes": ("virement",)},
)


def disponibles(pays: str | None) -> list[Passerelle]:
    return [p for p in REGISTRE.values() if p.configuree() and p.disponible_pour(pays)]


def indisponibles(pays: str | None) -> list[dict]:
    """Passerelles codées mais pas activées sur ce serveur (ex. Stripe tant que STRIPE_ENABLED=false), puis moyens à venir. Les passerelles d'un autre pays sont masquées."""
    liste = [{"code": p.code, "nom": p.nom, "methodes": list(p.methodes)} for p in REGISTRE.values()
             if p.code != "sandbox" and not p.configuree() and p.disponible_pour(pays)]
    return liste + [{"code": m["code"], "nom": m["nom"], "methodes": list(m["methodes"])} for m in A_VENIR]
