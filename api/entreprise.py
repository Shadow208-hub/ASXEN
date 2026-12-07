from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from core.dependencies import Ctx, get_ctx, require_admin
from core.mot_de_passe import exiger_politique
from core.pays import defauts_pays
from core.security import security
from models._commun import maintenant
from models.role import Role
from models.utilisateur import Utilisateur
from schemas.entreprise import EntrepriseOut, EntrepriseUpdate, UtilisateurCreate, UtilisateurOut, UtilisateurUpdate
from services.demo_service import creer_donnees_demo
from services.journal_service import lister_journal
from services.usage_service import UsageService

router = APIRouter()


@router.get("", response_model=EntrepriseOut)
def lire(ctx: Ctx = Depends(get_ctx)):
    return ctx.entreprise


@router.patch("", response_model=EntrepriseOut)
def modifier(payload: EntrepriseUpdate, ctx: Ctx = Depends(require_admin)):
    champs = payload.model_dump(exclude_unset=True)
    if "pays" in champs and champs["pays"]:
        champs["pays"] = champs["pays"].upper()
    if "devise" in champs and champs["devise"]:
        champs["devise"] = champs["devise"].upper()
        if champs["devise"] != ctx.entreprise.devise and _a_des_pieces(ctx):
            raise HTTPException(422, "La devise de gestion ne peut plus changer une fois des documents émis (elle fige vos historiques). Chaque document peut toutefois être émis dans une autre devise.")
    for k, v in champs.items():
        setattr(ctx.entreprise, k, v)
    ctx.journaliser("entreprise.modifiee", "entreprise", ctx.entreprise.id, ", ".join(champs))
    ctx.db.commit()
    return ctx.entreprise


def _a_des_pieces(ctx: Ctx) -> bool:
    from models.piece import Piece
    return ctx.db.execute(select(Piece.id).where(Piece.entreprise_id == ctx.entreprise.id).limit(1)).first() is not None


@router.get("/usage")
def usage(ctx: Ctx = Depends(get_ctx)):
    return {"plan": ctx.plan, "statut": ctx.statut_plan, **UsageService(ctx.db, ctx.entreprise.id).resume(ctx.limites)}


@router.get("/journal")
def journal(ctx: Ctx = Depends(require_admin)):
    noms = {u.id: u.nom_complet for u in ctx.db.execute(select(Utilisateur).where(Utilisateur.entreprise_id == ctx.entreprise.id)).scalars()}
    return [{"id": j.id, "action": j.action, "entite": j.entite, "entite_id": j.entite_id, "detail": j.detail, "utilisateur": noms.get(j.utilisateur_id), "date": j.created_at}
            for j in lister_journal(ctx.db, ctx.entreprise.id)]


@router.post("/demo", status_code=201)
def demo(ctx: Ctx = Depends(require_admin)):
    """Charge un petit jeu de données de démonstration pour explorer l'application."""
    return creer_donnees_demo(ctx)


# --- équipe -----------------------------------------------------------------
@router.get("/equipe", response_model=list[UtilisateurOut])
def equipe(ctx: Ctx = Depends(require_admin)):
    return list(ctx.db.execute(select(Utilisateur).where(Utilisateur.entreprise_id == ctx.entreprise.id).order_by(Utilisateur.id)).scalars())


@router.post("/equipe", response_model=UtilisateurOut, status_code=201)
def ajouter_membre(payload: UtilisateurCreate, ctx: Ctx = Depends(require_admin)):
    if payload.role == Role.OWNER:
        raise HTTPException(422, "Il ne peut y avoir qu'un propriétaire.")
    email = str(payload.email).lower().strip()
    exiger_politique(payload.mot_de_passe, email=email, noms=(payload.nom, payload.prenom, ctx.entreprise.nom))
    if ctx.db.execute(select(Utilisateur.id).where(Utilisateur.email == email)).first():
        raise HTTPException(409, "Cette adresse e-mail est déjà utilisée.")
    UsageService(ctx.db, ctx.entreprise.id).verifier(ctx.limites, "utilisateurs")
    u = Utilisateur(entreprise_id=ctx.entreprise.id, nom=payload.nom, prenom=payload.prenom, email=email, telephone=payload.telephone, role=payload.role,
                    password_hasher=security.hasher(payload.mot_de_passe), version_session=0, echecs_connexion=0, mdp_change_le=maintenant())
    ctx.db.add(u)
    ctx.journaliser("equipe.ajout", "utilisateur", None, email)
    ctx.db.commit()
    return u


@router.patch("/equipe/{user_id}", response_model=UtilisateurOut)
def modifier_membre(user_id: int, payload: UtilisateurUpdate, ctx: Ctx = Depends(require_admin)):
    u = ctx.db.execute(select(Utilisateur).where(Utilisateur.id == user_id, Utilisateur.entreprise_id == ctx.entreprise.id)).scalar_one_or_none()
    if u is None:
        raise HTTPException(404, "Utilisateur introuvable.")
    if u.id != ctx.user.id and u.role in (Role.OWNER, Role.ADMIN) and ctx.user.role != Role.OWNER:
        raise HTTPException(403, "Seul le propriétaire peut modifier ce compte.")       # sinon un administrateur pourrait reprendre le compte du propriétaire
    champs = payload.model_dump(exclude_unset=True)
    if u.role == Role.OWNER and (champs.get("role") not in (None, Role.OWNER) or champs.get("is_active") is False):
        raise HTTPException(422, "Le propriétaire ne peut être ni rétrogradé ni désactivé.")
    if champs.get("role") == Role.OWNER and u.role != Role.OWNER:
        raise HTTPException(422, "Il ne peut y avoir qu'un propriétaire.")
    if champs.get("is_active") is True and not u.is_active:
        UsageService(ctx.db, ctx.entreprise.id).verifier(ctx.limites, "utilisateurs")
    mdp = champs.pop("mot_de_passe", None)
    if mdp:
        exiger_politique(mdp, email=u.email, noms=(champs.get("nom") or u.nom, champs.get("prenom") or u.prenom, ctx.entreprise.nom))
        u.password_hasher = security.hasher(mdp)
        u.version_session = int(u.version_session or 0) + 1          # ses anciennes sessions sont fermées
        u.mdp_change_le, u.echecs_connexion, u.verrouille_jusqua = maintenant(), 0, None
        ctx.journaliser("equipe.mdp_change", "utilisateur", u.id)
    for k, v in champs.items():
        setattr(u, k, v)
    ctx.journaliser("equipe.modification", "utilisateur", u.id)
    ctx.db.commit()
    return u


@router.post("/equipe/{user_id}/reinitialiser-2fa", response_model=UtilisateurOut)
def reinitialiser_2fa(user_id: int, ctx: Ctx = Depends(require_admin)):
    """Collaborateur qui a perdu son téléphone ET ses codes de secours : un administrateur lève sa double authentification (il pourra la réactiver)."""
    u = ctx.db.execute(select(Utilisateur).where(Utilisateur.id == user_id, Utilisateur.entreprise_id == ctx.entreprise.id)).scalar_one_or_none()
    if u is None:
        raise HTTPException(404, "Utilisateur introuvable.")
    if u.id == ctx.user.id:
        raise HTTPException(422, "Désactivez votre propre double authentification depuis « Mon compte ».")
    if u.role in (Role.OWNER, Role.ADMIN) and ctx.user.role != Role.OWNER:
        raise HTTPException(403, "Seul le propriétaire peut modifier ce compte.")
    u.totp_actif, u.totp_secret, u.totp_dernier_pas, u.codes_secours = False, None, None, None
    u.version_session = int(u.version_session or 0) + 1
    ctx.journaliser("equipe.2fa_reinitialise", "utilisateur", u.id)
    ctx.db.commit()
    return u
