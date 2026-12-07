"""Dépendances FastAPI : authentification, contexte entreprise, rôles, plan."""
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from core.auth import AuthManager
from core.database import get_db
from core.exceptions import PermissionDeniedException
from core.permissions import a_permission
from core.ratelimit import limite_api
from models.entreprise import Entreprise
from models.role import ROLES_ADMIN, ROLES_GESTION, Role
from models.systeme import Journal
from models.utilisateur import Utilisateur
from services.billing.plans import limites as limites_plan, plan_effectif

bearer_scheme = HTTPBearer(auto_error=False)
auth_manager = AuthManager()


@dataclass
class Ctx:
    """Contexte d'une requête authentifiée : tout est filtré par `entreprise.id`."""
    db: Session
    user: Utilisateur
    entreprise: Entreprise
    plan: str
    statut_plan: str

    @property
    def limites(self) -> dict:
        return limites_plan(self.plan)

    @property
    def entreprise_id(self) -> int:
        return self.entreprise.id

    def journaliser(self, action: str, entite: str | None = None, entite_id: int | None = None, detail: str | None = None) -> None:
        self.db.add(Journal(entreprise_id=self.entreprise.id, utilisateur_id=self.user.id, action=action, entite=entite, entite_id=entite_id, detail=(detail or "")[:255]))


def get_current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme), db: Session = Depends(get_db)) -> Utilisateur:
    if not credentials:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Authentification requise", headers={"WWW-Authenticate": "Bearer"})
    return auth_manager.utilisateur_du_jeton(credentials.credentials, db)


def get_ctx(request: Request, user: Utilisateur = Depends(get_current_user), db: Session = Depends(get_db)) -> Ctx:
    limite_api(request)
    entreprise = db.get(Entreprise, user.entreprise_id)
    if entreprise is None or not entreprise.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Entreprise désactivée")
    plan, statut = plan_effectif(entreprise)
    return Ctx(db=db, user=user, entreprise=entreprise, plan=plan, statut_plan=statut)


def role_requis(*roles: Role):
    def _dep(ctx: Ctx = Depends(get_ctx)) -> Ctx:
        if ctx.user.role not in roles:
            raise PermissionDeniedException("Action réservée à un rôle supérieur.")
        return ctx
    return _dep


require_gestion = role_requis(*ROLES_GESTION)
require_admin = role_requis(*ROLES_ADMIN)
require_owner = role_requis(Role.OWNER)


def acces(permission: str, module: str | None = None):
    """Dépendance : l'utilisateur doit avoir `permission` et, le cas échéant, le module sectoriel doit être actif pour son entreprise."""
    def _dep(ctx: Ctx = Depends(get_ctx)) -> Ctx:
        if not a_permission(ctx.user.role, permission):
            raise PermissionDeniedException("Action réservée à un rôle supérieur.")
        if module:
            from services.module_service import exiger_module
            exiger_module(ctx.db, ctx.entreprise.id, module)
        return ctx
    return _dep
