"""Matrice rôle → permissions. Les rôles existants (owner, admin, manager, employee) sont conservés ;
les nouvelles routes (commandes, sites, modules sectoriels) s'appuient sur des permissions nommées."""
from models.role import Role

TOUTES = frozenset({
    "commandes.lire", "commandes.ecrire", "sites.lire", "sites.ecrire", "stock.transferer", "modules.gerer", "commerce.lire",
    "agriculture.lire", "agriculture.ecrire", "journal.lire", "abonnement.gerer",
})

PERMISSIONS: dict[Role, frozenset[str]] = {
    Role.OWNER: TOUTES,
    Role.ADMIN: TOUTES - {"abonnement.gerer"},
    Role.MANAGER: frozenset({"commandes.lire", "commandes.ecrire", "sites.lire", "stock.transferer", "commerce.lire", "agriculture.lire", "agriculture.ecrire"}),
    Role.EMPLOYEE: frozenset({"commandes.lire", "sites.lire", "commerce.lire", "agriculture.lire"}),
}


def a_permission(role: Role, permission: str) -> bool:
    return permission in PERMISSIONS.get(role, frozenset())


def permissions_de(role: Role) -> list[str]:
    return sorted(PERMISSIONS.get(role, frozenset()))
