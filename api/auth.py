from datetime import datetime, timedelta, timezone
import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from core import totp
from core.Config import settings
from core.database import get_db
from core.dependencies import Ctx, get_ctx
from core.exceptions import ErreurCodee
from core.modules import SECTEURS, module_du_secteur
from core.mot_de_passe import exiger_politique
from core.pays import defauts_pays
from core.permissions import permissions_de
from core.ratelimit import compter, ip_client, limite_auth, noter, oublier
from core.security import security
from models._commun import maintenant
from models.entreprise import Entreprise
from models.module import ModuleEntreprise
from models.role import Role
from models.systeme import Journal
from models.utilisateur import Utilisateur
from schemas.auth import Code2FA, ConnexionRequest, Desactivation2FA, InscriptionRequest, MotDePasseChange, MotDePasseOublie, MotDePasseReinit, SuppressionCompte
from schemas.entreprise import EntrepriseOut, UtilisateurOut
from services import email_service
from services.module_service import codes_actifs

router = APIRouter()
log = logging.getLogger("iapme.auth")
_FAUX_HASH = security.hasher("mot-de-passe-factice")     # égalise le temps de réponse quand l'e-mail est inconnu
FENETRE_ECHECS = 15 * 60                                  # secondes : fenêtre du compteur d'échecs par e-mail (en mémoire, valable aussi pour les e-mails inconnus)
VERROU_MAX_MINUTES = 240


# --------------------------------------------------------------------------- utilitaires
def _aware(d: datetime | None) -> datetime | None:
    return d if d is None or d.tzinfo else d.replace(tzinfo=timezone.utc)


def _journal(db: Session, user: Utilisateur, action: str, detail: str = "") -> None:
    db.add(Journal(entreprise_id=user.entreprise_id, utilisateur_id=user.id, action=action, entite="utilisateur", entite_id=user.id, detail=detail[:255]))


def _jeton(user: Utilisateur) -> str:
    return security.creer_jeton(str(user.id), "access", role=user.role.value, v=int(user.version_session or 0))


def _session(user: Utilisateur, entreprise: Entreprise) -> dict:
    return {"access_token": _jeton(user), "token_type": "bearer", "utilisateur": UtilisateurOut.model_validate(user), "entreprise": EntrepriseOut.model_validate(entreprise)}


def _noms(user_noms: tuple, entreprise_nom: str = "") -> tuple[str, ...]:
    return tuple(n for n in (*user_noms, entreprise_nom) if n)


def _renouveler_secret(user: Utilisateur, mdp: str) -> None:
    """Nouveau mot de passe : invalide toutes les sessions ouvertes, lève le verrouillage."""
    user.password_hasher = security.hasher(mdp)
    user.version_session = int(user.version_session or 0) + 1
    user.mdp_change_le = maintenant()
    user.echecs_connexion = 0
    user.verrouille_jusqua = None


def _trop_de_tentatives() -> ErreurCodee:
    # Même réponse pour un compte existant et pour un e-mail inconnu : aucune information sur l'existence du compte.
    return ErreurCodee(429, "Trop de tentatives. Réessayez plus tard ou réinitialisez votre mot de passe.", "trop_de_tentatives")


def _echec(db: Session, user: Utilisateur | None, cle_email: str, ip: str, motif: str) -> None:
    noter(cle_email)
    if user is not None:
        user.echecs_connexion = int(user.echecs_connexion or 0) + 1
        maximum = max(1, settings.LOGIN_MAX_ECHECS)
        if user.echecs_connexion % maximum == 0:
            serie = user.echecs_connexion // maximum
            minutes = min(settings.LOGIN_VERROU_MINUTES * 2 ** (serie - 1), VERROU_MAX_MINUTES)
            user.verrouille_jusqua = maintenant() + timedelta(minutes=minutes)
            _journal(db, user, "auth.verrouillage", f"{minutes} min · {ip}")
            log.warning("Compte verrouillé %d min (%d échecs) : user=%s ip=%s", minutes, user.echecs_connexion, user.id, ip)
        else:
            _journal(db, user, "auth.echec", f"{motif} · {ip}")
        db.commit()


def _verifier_second_facteur(user: Utilisateur, code: str) -> bool:
    """TOTP (anti-rejeu) ou code de secours à usage unique ; met à jour l'utilisateur en cas de succès (le commit est fait par l'appelant)."""
    secret = totp.dechiffrer(user.totp_secret or "")
    if secret is None:
        log.error("Secret 2FA illisible pour user=%s (SECRET_KEY modifiée ?) : connexion refusée.", user.id)
        return False
    pas = totp.verifier(secret, code, user.totp_dernier_pas)
    if pas is not None:
        user.totp_dernier_pas = pas
        return True
    reste = totp.consommer_code_secours(user.codes_secours, code)
    if reste is not None:
        user.codes_secours = reste
        return True
    return False


# --------------------------------------------------------------------------- inscription / connexion
@router.post("/register", status_code=status.HTTP_201_CREATED, dependencies=[Depends(limite_auth)])
def inscription(payload: InscriptionRequest, db: Session = Depends(get_db)):
    email = str(payload.email).lower().strip()
    if db.execute(select(Utilisateur.id).where(Utilisateur.email == email)).first() or db.execute(select(Entreprise.id).where(Entreprise.email == email)).first():
        raise HTTPException(409, "Cette adresse e-mail est déjà utilisée.")
    exiger_politique(payload.mot_de_passe, email=email, noms=_noms((payload.nom, payload.prenom), payload.entreprise_nom))
    pays = payload.pays.upper()
    defauts = defauts_pays(pays)
    devise = (payload.devise or defauts["devise"]).upper()
    if len(devise) != 3 or not devise.isalpha():
        raise HTTPException(422, "Devise invalide.")
    ent = Entreprise(nom=payload.entreprise_nom.strip(), email=email, telephone=payload.telephone, pays=pays, devise=devise,
                     langue=payload.langue if payload.langue in ("fr", "en", "es", "pt") else defauts["langue"], fuseau=payload.fuseau or "UTC",
                     tva_defaut=defauts["tva"], api_key=security.generate_api_key(), plan="gratuit", essai_fin=maintenant() + timedelta(days=settings.TRIAL_DAYS))
    db.add(ent)
    db.flush()
    user = Utilisateur(entreprise_id=ent.id, nom=payload.nom.strip(), prenom=payload.prenom.strip(), email=email, telephone=payload.telephone,
                       password_hasher=security.hasher(payload.mot_de_passe), role=Role.OWNER, version_session=0, echecs_connexion=0, mdp_change_le=maintenant())
    user.update_login()
    db.add(user)
    db.add(Journal(entreprise_id=ent.id, action="entreprise.creee", detail=ent.nom))
    if payload.secteur:
        if payload.secteur not in SECTEURS:
            raise HTTPException(422, "Secteur inconnu.")
        ent.secteur_activite = payload.secteur
        code = module_du_secteur(payload.secteur)
        if code:
            db.add(ModuleEntreprise(entreprise_id=ent.id, code=code, actif=True))     # l'essai Premium couvre le quota de modules à l'inscription
    db.commit()
    return _session(user, ent)


@router.post("/login", dependencies=[Depends(limite_auth)])
def connexion(payload: ConnexionRequest, request: Request, db: Session = Depends(get_db)):
    email = str(payload.email).lower().strip()
    cle_email, ip = f"echec-login:{email}", ip_client(request)
    user = db.execute(select(Utilisateur).where(Utilisateur.email == email)).scalar_one_or_none()
    verrou = _aware(user.verrouille_jusqua) if user else None
    if compter(cle_email, FENETRE_ECHECS) >= settings.LOGIN_MAX_ECHECS or (verrou and verrou > maintenant()):
        raise _trop_de_tentatives()
    ok = security.verify_password(payload.mot_de_passe, user.password_hasher if user else _FAUX_HASH)
    if not user or not ok or not user.is_active:
        _echec(db, user if (user and not ok) else None, cle_email, ip, "mot de passe")
        raise HTTPException(401, "E-mail ou mot de passe incorrect.", headers={"WWW-Authenticate": "Bearer"})
    if user.totp_actif:
        if not payload.code:
            raise ErreurCodee(401, "Saisissez le code de votre application d'authentification (ou un code de secours).", "2fa_requis")
        if not _verifier_second_facteur(user, payload.code):
            _echec(db, user, cle_email, ip, "code 2FA")
            raise ErreurCodee(401, "Code de vérification incorrect.", "2fa_invalide")
    ent = db.get(Entreprise, user.entreprise_id)
    if ent is None or not ent.is_active:
        raise HTTPException(403, "Entreprise désactivée.")
    oublier(cle_email)
    user.echecs_connexion = 0
    user.verrouille_jusqua = None
    user.update_login()
    _journal(db, user, "auth.connexion", ip)
    db.commit()
    return _session(user, ent)


@router.get("/me")
def moi(ctx: Ctx = Depends(get_ctx)):
    return {"utilisateur": UtilisateurOut.model_validate(ctx.user), "entreprise": EntrepriseOut.model_validate(ctx.entreprise), "plan": ctx.plan, "statut_plan": ctx.statut_plan,
            "limites": ctx.limites,
            "permissions": permissions_de(ctx.user.role), "modules": sorted(codes_actifs(ctx.db, ctx.entreprise.id))}


# --------------------------------------------------------------------------- mot de passe
@router.post("/mot-de-passe-oublie", status_code=202, dependencies=[Depends(limite_auth)])
def mot_de_passe_oublie(payload: MotDePasseOublie, taches: BackgroundTasks, db: Session = Depends(get_db)):
    user = db.execute(select(Utilisateur).where(Utilisateur.email == str(payload.email).lower().strip(), Utilisateur.is_active.is_(True))).scalar_one_or_none()
    reponse: dict = {"message": "Si ce compte existe, un e-mail de réinitialisation vient d'être envoyé."}
    if user:
        jeton = security.creer_jeton(str(user.id), "reset", minutes=60, empreinte=user.password_hasher[-12:])
        lien = f"{settings.PUBLIC_URL.rstrip('/')}/?reset={jeton}"
        if email_service.configure():
            taches.add_task(email_service.envoyer, user.email, "IAPME — réinitialisation du mot de passe", f"Pour choisir un nouveau mot de passe (valable 1 h) : {lien}")
        elif not settings.is_production:
            reponse["lien_dev"] = lien       # pratique en local sans serveur SMTP ; jamais exposé en production
    return reponse


@router.post("/reinitialiser", dependencies=[Depends(limite_auth)])
def reinitialiser(payload: MotDePasseReinit, db: Session = Depends(get_db)):
    data = security.lire_jeton(payload.jeton, "reset")
    user = db.get(Utilisateur, int(data["sub"])) if data else None
    if not user or user.password_hasher[-12:] != data.get("empreinte"):
        raise HTTPException(400, "Lien invalide ou expiré.")
    ent = db.get(Entreprise, user.entreprise_id)
    exiger_politique(payload.mot_de_passe, email=user.email, noms=_noms((user.nom, user.prenom), ent.nom if ent else ""))
    _renouveler_secret(user, payload.mot_de_passe)
    oublier(f"echec-login:{user.email}")
    _journal(db, user, "utilisateur.mdp_reinitialise")
    db.commit()
    return {"message": "Mot de passe mis à jour."}


@router.post("/changer-mot-de-passe", dependencies=[Depends(limite_auth)])
def changer_mot_de_passe(payload: MotDePasseChange, ctx: Ctx = Depends(get_ctx)):
    if not security.verify_password(payload.ancien, ctx.user.password_hasher):
        raise HTTPException(400, "Ancien mot de passe incorrect.")
    if payload.nouveau == payload.ancien:
        raise HTTPException(422, "Le nouveau mot de passe doit être différent de l'ancien.")
    exiger_politique(payload.nouveau, email=ctx.user.email, noms=_noms((ctx.user.nom, ctx.user.prenom), ctx.entreprise.nom))
    _renouveler_secret(ctx.user, payload.nouveau)
    ctx.journaliser("utilisateur.mdp_change", "utilisateur", ctx.user.id)
    ctx.db.commit()
    # Les autres appareils sont déconnectés ; celui-ci reçoit un jeton neuf.
    return {"message": "Mot de passe mis à jour.", "access_token": _jeton(ctx.user)}


@router.post("/deconnexion-globale")
def deconnexion_globale(ctx: Ctx = Depends(get_ctx)):
    """« Se déconnecter partout » : invalide tous les jetons émis jusqu'ici (téléphone perdu, session oubliée…) et renvoie un jeton neuf pour cet appareil."""
    ctx.user.version_session = int(ctx.user.version_session or 0) + 1
    ctx.journaliser("utilisateur.deconnexion_globale", "utilisateur", ctx.user.id)
    ctx.db.commit()
    return {"access_token": _jeton(ctx.user)}


# --------------------------------------------------------------------------- double authentification (TOTP)
@router.get("/securite")
def securite(ctx: Ctx = Depends(get_ctx)):
    u = ctx.user
    return {"totp_actif": bool(u.totp_actif), "codes_secours_restants": totp.nombre_codes_secours(u.codes_secours) if u.totp_actif else 0,
            "mdp_change_le": u.mdp_change_le, "derniere_connexion": u.last_login}


@router.post("/2fa/preparer")
def preparer_2fa(ctx: Ctx = Depends(get_ctx)):
    if ctx.user.totp_actif:
        raise HTTPException(409, "La double authentification est déjà activée.")
    secret = totp.nouveau_secret()
    ctx.user.totp_secret = totp.chiffrer(secret)
    ctx.user.totp_dernier_pas = None
    ctx.db.commit()
    return {"secret": secret, "uri": totp.uri(secret, ctx.user.email)}


@router.post("/2fa/activer", dependencies=[Depends(limite_auth)])
def activer_2fa(payload: Code2FA, ctx: Ctx = Depends(get_ctx)):
    u = ctx.user
    secret = totp.dechiffrer(u.totp_secret or "") if u.totp_secret else None
    if u.totp_actif or not secret:
        raise HTTPException(409, "Démarrez d'abord l'activation de la double authentification.")
    pas = totp.verifier(secret, payload.code)
    if pas is None:
        raise HTTPException(422, "Code incorrect. Vérifiez l'heure de votre téléphone et réessayez.")
    codes, empreintes = totp.generer_codes_secours()
    u.totp_actif, u.totp_dernier_pas, u.codes_secours = True, pas, empreintes
    ctx.journaliser("utilisateur.2fa_active", "utilisateur", u.id)
    ctx.db.commit()
    return {"codes_secours": codes}


@router.post("/2fa/desactiver", dependencies=[Depends(limite_auth)])
def desactiver_2fa(payload: Desactivation2FA, ctx: Ctx = Depends(get_ctx)):
    u = ctx.user
    if not u.totp_actif:
        raise HTTPException(409, "La double authentification n'est pas activée.")
    if not security.verify_password(payload.mot_de_passe, u.password_hasher):
        raise HTTPException(400, "Mot de passe incorrect.")
    if not _verifier_second_facteur(u, payload.code):
        raise HTTPException(400, "Code de vérification incorrect.")
    u.totp_actif, u.totp_secret, u.totp_dernier_pas, u.codes_secours = False, None, None, None
    ctx.journaliser("utilisateur.2fa_desactive", "utilisateur", u.id)
    ctx.db.commit()
    return {"message": "Double authentification désactivée."}


@router.post("/compte/supprimer", dependencies=[Depends(limite_auth)])
def supprimer_compte(payload: SuppressionCompte, ctx: Ctx = Depends(get_ctx)):
    """Suppression définitive demandée par l'utilisateur (exigée par les boutiques d'applications et par le droit à l'effacement).
    Un membre supprime son propre accès. Le propriétaire supprime l'entreprise ET toutes ses données (la suppression en cascade est faite par la base)."""
    u = ctx.user
    if not payload.confirmer:
        raise HTTPException(422, "Confirmez que vous avez compris que la suppression est définitive.")
    if not security.verify_password(payload.mot_de_passe, u.password_hasher):
        raise HTTPException(400, "Mot de passe incorrect.")
    if u.totp_actif:
        if not payload.code or not _verifier_second_facteur(u, payload.code):
            raise ErreurCodee(401, "Code de vérification incorrect.", "2fa_invalide" if payload.code else "2fa_requis")
    ent_id, role, entreprise = u.entreprise_id, u.role, ctx.entreprise
    if role == Role.OWNER:
        ctx.db.delete(entreprise)
    else:
        ctx.journaliser("utilisateur.supprime", "utilisateur", u.id)     # trace sans donnée personnelle (l'identifiant seul)
        ctx.db.delete(u)
    ctx.db.commit()
    log.info("Compte supprimé à la demande de l'utilisateur : entreprise=%s role=%s", ent_id, role.value)
    return {"supprime": True, "entreprise_supprimee": role == Role.OWNER}
