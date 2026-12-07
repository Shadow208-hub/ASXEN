"""Catalogue des modules sectoriels. Le noyau (clients, produits, stock, ventes, dépenses, commandes, entrepôts) est toujours actif ;
chaque module est indépendant et s'active par entreprise. Les libellés sont traduits côté interface (clés `mod.<code>`)."""

SECTEURS = ("commerce", "agriculture", "transport", "btp", "services", "industrie", "autre")

MODULES: dict[str, dict] = {
    "commerce": {"disponible": True},
    "agriculture": {"disponible": True},
    "transport": {"disponible": False},
    "btp": {"disponible": False},
    "services": {"disponible": False},
    "industrie": {"disponible": False},
}


def module_du_secteur(secteur: str | None) -> str | None:
    """Module recommandé pour un secteur (le même code), s'il est disponible."""
    return secteur if secteur in MODULES and MODULES[secteur]["disponible"] else None
