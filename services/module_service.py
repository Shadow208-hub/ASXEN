"""Activation des modules sectoriels par entreprise."""
from sqlalchemy import select

from core.dependencies import Ctx
from core.exceptions import ErreurMetier, ModuleInactifException
from core.modules import MODULES, SECTEURS, module_du_secteur
from models._commun import maintenant
from models.module import ModuleEntreprise
from services.usage_service import UsageService


def codes_actifs(db, entreprise_id: int) -> set[str]:
    return set(db.execute(select(ModuleEntreprise.code).where(ModuleEntreprise.entreprise_id == entreprise_id, ModuleEntreprise.actif.is_(True))).scalars())


def exiger_module(db, entreprise_id: int, code: str) -> None:
    if code not in codes_actifs(db, entreprise_id):
        raise ModuleInactifException(code)


def catalogue(ctx: Ctx) -> dict:
    actifs = codes_actifs(ctx.db, ctx.entreprise.id)
    secteur = ctx.entreprise.secteur_activite if ctx.entreprise.secteur_activite in SECTEURS else None
    return {"secteur": secteur, "secteurs": list(SECTEURS), "limite": ctx.limites.get("modules"), "actifs": sorted(actifs),
            "modules": [{"code": c, "disponible": m["disponible"], "actif": c in actifs, "recommande": c == module_du_secteur(secteur)} for c, m in MODULES.items()]}


def activer(ctx: Ctx, code: str) -> None:
    m = MODULES.get(code)
    if m is None:
        raise ErreurMetier("Module inconnu.")
    if not m["disponible"]:
        raise ErreurMetier("Ce module n'est pas encore disponible.")
    ligne = ctx.db.execute(select(ModuleEntreprise).where(ModuleEntreprise.entreprise_id == ctx.entreprise.id, ModuleEntreprise.code == code)).scalar_one_or_none()
    if ligne is not None and ligne.actif:
        return
    UsageService(ctx.db, ctx.entreprise.id).verifier(ctx.limites, "modules")
    if ligne is None:
        ctx.db.add(ModuleEntreprise(entreprise_id=ctx.entreprise.id, code=code, actif=True))
    else:
        ligne.actif, ligne.active_le = True, maintenant()
    ctx.journaliser("module.active", "module", None, code)


def desactiver(ctx: Ctx, code: str) -> None:
    ligne = ctx.db.execute(select(ModuleEntreprise).where(ModuleEntreprise.entreprise_id == ctx.entreprise.id, ModuleEntreprise.code == code)).scalar_one_or_none()
    if ligne is not None and ligne.actif:
        ligne.actif = False
        ctx.journaliser("module.desactive", "module", None, code)


def definir_secteur(ctx: Ctx, secteur: str, activer_recommande: bool = True) -> str | None:
    """Enregistre le secteur ; active le module correspondant s'il existe et si le plan le permet. Renvoie le module activé."""
    if secteur not in SECTEURS:
        raise ErreurMetier("Secteur inconnu.")
    ctx.entreprise.secteur_activite = secteur
    ctx.journaliser("entreprise.secteur", "entreprise", ctx.entreprise.id, secteur)
    code = module_du_secteur(secteur)
    if code and activer_recommande and code not in codes_actifs(ctx.db, ctx.entreprise.id):
        activer(ctx, code)
        return code
    return None
