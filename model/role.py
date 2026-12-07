from enum import Enum


class Role(str, Enum):
    OWNER = "owner"        # propriétaire : tout, y compris abonnement
    ADMIN = "admin"        # administrateur : équipe, paramètres
    MANAGER = "manager"    # gérant : ventes, stock, dépenses, rapports
    EMPLOYEE = "employee"  # vendeur / caissier : ventes et encaissements


ROLES_GESTION = (Role.OWNER, Role.ADMIN, Role.MANAGER)
ROLES_ADMIN = (Role.OWNER, Role.ADMIN)
