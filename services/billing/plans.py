"""Catalogue des plans, quotas et tarification régionale (PPP).

Prix de référence en EUR (devise de base). Le prix affiché est ajusté selon le pays de l'entreprise
(parité de pouvoir d'achat) puis converti dans la devise locale pour l'information ; le débit se fait
dans la devise acceptée par la passerelle choisie.
"""
from datetime import datetime, timezone
from decimal import Decimal

from core.money import arrondi_prix_local, d, q

# None = illimité
PLANS: dict[str, dict] = {
    "gratuit": {
        "nom": "Gratuit", "prix_mensuel_eur": Decimal("0"),
        "limites": {"utilisateurs": 1, "produits": 100, "clients": 100, "pieces_mois": 30, "ocr_pages_mois": 15, "ia_appels_mois": 0, "relances_auto": False, "import": True, "pdf_marque": True, "modules": 1},
    },
    "standard": {
        "nom": "Standard", "prix_mensuel_eur": Decimal("9"),
        "limites": {"utilisateurs": 3, "produits": 2000, "clients": 2000, "pieces_mois": None, "ocr_pages_mois": 200, "ia_appels_mois": 60, "relances_auto": True, "import": True, "pdf_marque": False, "modules": 2},
    },
    "premium": {
        "nom": "Premium", "prix_mensuel_eur": Decimal("24"),
        "limites": {"utilisateurs": 10, "produits": None, "clients": None, "pieces_mois": None, "ocr_pages_mois": 1000, "ia_appels_mois": 500, "relances_auto": True, "import": True, "pdf_marque": False, "modules": None},
    },
}
ORDRE_PLANS = ["gratuit", "standard", "premium"]
MOIS_OFFERTS_ANNUEL = 2     # annuel = 10 mois payés pour 12

# Regroupement indicatif inspiré des classes de revenu de la Banque mondiale. À ajuster selon vos tests de conversion.
# Garde-fou : coefficient jamais inférieur à 0,35.
PALIER_BAS_REVENU = {"BF", "BI", "CF", "TD", "CD", "ER", "ET", "GM", "GN", "GW", "LR", "MG", "MW", "ML", "MZ", "NE", "RW", "SL", "SO", "SS",
                     "SD", "SY", "TG", "UG", "YE", "AF", "NP", "HT", "MM"}
PALIER_REVENU_MOYEN_INF = {"CM", "CI", "SN", "GH", "NG", "KE", "TZ", "ZM", "ZW", "AO", "BJ", "CG", "DJ", "EG", "MA", "DZ", "TN", "IN",
                           "PK", "BD", "LK", "KH", "LA", "PH", "VN", "UZ", "KG", "TJ", "HN", "NI", "SV", "BO", "MR", "LS", "GQ"}
PALIER_REVENU_MOYEN_SUP = {"ZA", "BW", "NA", "GA", "MU", "MX", "BR", "AR", "CO", "PE", "EC", "PY", "CR", "DO", "GT", "JM", "TH", "MY", "CN",
                           "TR", "RU", "UA", "KZ", "AZ", "GE", "AM", "AL", "RS", "BA", "MK", "ME", "BG", "RO", "LB", "IQ", "JO", "ID", "CU", "VE"}
COEF_PALIERS = {"haut": Decimal("1"), "moyen_sup": Decimal("0.75"), "moyen_inf": Decimal("0.5"), "bas": Decimal("0.35")}


def palier_pays(pays: str | None) -> tuple[str, Decimal]:
    pays = (pays or "").upper()
    if pays in PALIER_BAS_REVENU:
        nom = "bas"
    elif pays in PALIER_REVENU_MOYEN_INF:
        nom = "moyen_inf"
    elif pays in PALIER_REVENU_MOYEN_SUP:
        nom = "moyen_sup"
    else:
        nom = "haut"
    return nom, COEF_PALIERS[nom]


def prix_eur(plan: str, cycle: str, pays: str | None) -> tuple[Decimal, Decimal, str]:
    """Retourne (prix_final_eur, coefficient_ppp, nom_palier) pour la période (un mois ou un an)."""
    base = PLANS[plan]["prix_mensuel_eur"]
    if base == 0:
        return Decimal("0"), Decimal("1"), "haut"
    palier, coef = palier_pays(pays)
    mensuel = base * coef
    total = mensuel * (12 - MOIS_OFFERTS_ANNUEL) if cycle == "annuel" else mensuel
    return q(total, "EUR"), coef, palier


def catalogue(pays: str | None, devise_locale: str, convertir) -> list[dict]:
    """Catalogue complet pour l'interface. `convertir(montant_eur, devise)` applique le taux de change."""
    sortie = []
    for code in ORDRE_PLANS:
        p = PLANS[code]
        entree = {"code": code, "nom": p["nom"], "limites": p["limites"], "prix": {}}
        for cycle in ("mensuel", "annuel"):
            eur, coef, palier = prix_eur(code, cycle, pays)
            local = arrondi_prix_local(convertir(eur, devise_locale), devise_locale) if eur > 0 else Decimal("0")
            entree["prix"][cycle] = {"eur": str(eur), "local": str(local), "devise_locale": devise_locale, "coef_ppp": str(coef), "palier": palier}
        sortie.append(entree)
    return sortie


def plan_effectif(entreprise, maintenant: datetime | None = None) -> tuple[str, str]:
    """(plan, statut) — statut : gratuit | actif | essai | expire."""
    maintenant = maintenant or datetime.now(timezone.utc)

    def _aware(dt):
        return dt if dt is None or dt.tzinfo else dt.replace(tzinfo=timezone.utc)

    fin, essai = _aware(entreprise.plan_fin), _aware(entreprise.essai_fin)
    if entreprise.plan != "gratuit" and fin and fin > maintenant:
        return entreprise.plan, "actif"
    if essai and essai > maintenant:
        return "premium", "essai"
    if entreprise.plan != "gratuit":
        return "gratuit", "expire"
    return "gratuit", "gratuit"


def limites(plan: str) -> dict:
    return PLANS[plan]["limites"]


def periode_apres(debut: datetime, cycle: str) -> datetime:
    """Fin de période : +1 mois ou +12 mois calendaires (jour ramené au dernier jour du mois si besoin)."""
    mois = 12 if cycle == "annuel" else 1
    m = debut.month - 1 + mois
    annee, mois_cible = debut.year + m // 12, m % 12 + 1
    from calendar import monthrange
    jour = min(debut.day, monthrange(annee, mois_cible)[1])
    return debut.replace(year=annee, month=mois_cible, day=jour)
