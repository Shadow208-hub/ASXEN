import html
import logging
import time

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from core.Config import settings
from core.database import get_db
from core.dependencies import Ctx, get_ctx, require_owner
from models.abonnement import PaiementAbonnement
from services.billing.facturation_service import FacturationError, FacturationService
from services.billing.passerelles import REGISTRE, ErreurPasserelle, SignatureInvalide
from services.billing.passerelles.outils import signature_valide

router = APIRouter()
log = logging.getLogger("iapme.billing")


class CheckoutIn(BaseModel):
    plan: str
    cycle: str = "mensuel"
    fournisseur: str
    telephone: str | None = None        # numéro à débiter (MTN MoMo)
    app: bool = False                   # demande émise par l'application mobile : le retour de paiement rouvre l'application


def _sortie_paiement(p: PaiementAbonnement) -> dict:
    return {"id": p.id, "reference": p.reference, "plan": p.plan, "cycle": p.cycle, "fournisseur": p.fournisseur, "statut": p.statut.value, "montant": float(p.montant),
            "devise": p.devise, "montant_eur": float(p.montant_eur), "date": p.date_paiement or p.created_at, "periode_fin": p.periode_fin,
            "attente": p.statut.value == "en_attente" and p.url_paiement is None}


@router.get("")
def offres(ctx: Ctx = Depends(get_ctx)):
    return FacturationService(ctx).offres()


@router.get("/historique")
def historique(ctx: Ctx = Depends(get_ctx)):
    return [_sortie_paiement(p) for p in FacturationService(ctx).historique()]


@router.post("/checkout", status_code=201)
def checkout(payload: CheckoutIn, ctx: Ctx = Depends(require_owner)):
    try:
        p = FacturationService(ctx).creer_checkout(payload.plan, payload.cycle, payload.fournisseur, payload.telephone, payload.app)
    except FacturationError as exc:
        raise HTTPException(422, str(exc)) from exc
    # url = None : paiement poussé sur le téléphone du client (MTN MoMo) ; l'interface interroge /paiements/{reference} jusqu'au résultat.
    return {"url": p.url_paiement, "reference": p.reference, "montant": float(p.montant), "devise": p.devise, "attente": p.url_paiement is None}


_derniere_relecture: dict[str, float] = {}        # référence → instant de la dernière relecture chez le prestataire (au plus une toutes les 4 s par paiement)


@router.get("/paiements/{reference}")
def statut_paiement(reference: str, ctx: Ctx = Depends(get_ctx)):
    p = ctx.db.execute(select(PaiementAbonnement).where(PaiementAbonnement.reference == reference, PaiementAbonnement.entreprise_id == ctx.entreprise.id)).scalar_one_or_none()
    if p is None:
        raise HTTPException(404, "Paiement introuvable.")
    maintenant = time.monotonic()
    if p.statut.value == "en_attente" and p.fournisseur != "sandbox" and maintenant - _derniere_relecture.get(reference, 0.0) >= 4.0:
        for k in [k for k, v in _derniere_relecture.items() if maintenant - v > 3600]:
            _derniere_relecture.pop(k, None)
        _derniere_relecture[reference] = maintenant
        try:                                         # l'état affiché vient toujours du prestataire, jamais du navigateur
            p = FacturationService(ctx).reverifier(p)
        except ErreurPasserelle as exc:
            log.info("Relecture du paiement %s impossible : %s", reference, exc)
    return _sortie_paiement(p)


def _issue_retour(code: str, reference: str, request: Request, db: Session) -> str:
    """'ok' | 'attente' | 'echec' d'après la vérification serveur (jamais d'après l'URL de retour)."""
    try:
        p = FacturationService(db=db).finaliser_retour(code, reference, dict(request.query_params))
    except ErreurPasserelle as exc:
        log.warning("Retour paiement non confirmé : %s", exc)
        return "attente"
    if p is not None and p.statut.value == "reussi":
        return "ok"
    return "attente" if p is not None and p.statut.value == "en_attente" else "echec"


@router.get("/retour/{code}/{reference}")
def retour(code: str, reference: str, request: Request, db: Session = Depends(get_db)):
    """Redirection de retour depuis la passerelle. L'état affiché vient de la vérification serveur, jamais de l'URL."""
    return RedirectResponse(f"/?paiement={_issue_retour(code, reference, request, db)}&ref={reference}", status_code=303)


@router.get("/retour-app/{code}/{reference}")
def retour_app(code: str, reference: str, request: Request, db: Session = Depends(get_db)):
    """Retour de paiement d'un client de l'application mobile : page qui rouvre l'application (iapme://paiement)."""
    return RedirectResponse(f"/static/retour-app.html?etat={_issue_retour(code, reference, request, db)}&ref={reference}", status_code=303)


@router.api_route("/webhooks/{code}", methods=["POST", "PUT", "GET"], include_in_schema=False)
async def webhook(code: str, request: Request, db: Session = Depends(get_db)):
    passerelle = REGISTRE.get(code)
    if passerelle is None or code == "sandbox" or not passerelle.configuree():
        raise HTTPException(404, "Passerelle inconnue ou non configurée.")
    corps = await request.body()
    if len(corps) > 1_000_000:
        raise HTTPException(413, "Corps trop volumineux.")
    if passerelle.verification_par_notification:
        # Notification non signée par le prestataire : seule NOTRE URL signée (ref + sig) est acceptée, et l'état est relu chez le prestataire.
        ref, sig = request.query_params.get("ref", ""), request.query_params.get("sig", "")
        if not signature_valide(code, ref, sig):
            log.warning("Notification %s rejetée : signature d'URL invalide", code)
            raise HTTPException(400, "Signature invalide.")
        try:
            FacturationService(db=db).reverifier_reference(code, ref)
        except ErreurPasserelle as exc:
            raise HTTPException(503, "Vérification impossible, réessayez.") from exc
        return {"recu": True}
    if request.method == "GET":
        raise HTTPException(405, "Méthode non autorisée.")
    en_tetes = {k.lower(): v for k, v in request.headers.items()}
    try:
        evenement = passerelle.lire_webhook(en_tetes, corps)
    except SignatureInvalide as exc:
        log.warning("Webhook %s rejeté : %s", code, exc)
        raise HTTPException(400, "Signature invalide.") from exc
    except ErreurPasserelle as exc:
        raise HTTPException(503, "Vérification impossible, réessayez.") from exc      # le prestataire rejouera l'envoi
    if evenement is not None:
        FacturationService(db=db).traiter_evenement(code, evenement)
    return {"recu": True}


# --- bac à sable (développement / démonstration) ----------------------------
@router.get("/sandbox/{reference}", response_class=HTMLResponse)
def sandbox_page(reference: str, db: Session = Depends(get_db)):
    if not REGISTRE["sandbox"].configuree():
        raise HTTPException(404)
    p = db.execute(select(PaiementAbonnement).where(PaiementAbonnement.reference == reference, PaiementAbonnement.fournisseur == "sandbox")).scalar_one_or_none()
    if p is None:
        raise HTTPException(404, "Paiement introuvable.")
    r = html.escape(reference)
    return HTMLResponse(f"""<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Paiement test</title>
<style>body{{font:16px system-ui;background:#f4f7f7;display:grid;place-items:center;min-height:100vh;margin:0}}main{{background:#fff;border-radius:16px;padding:32px;max-width:380px;box-shadow:0 8px 30px #0001}}
h1{{font-size:20px;margin:0 0 6px}}p{{color:#556;margin:6px 0 20px}}button{{width:100%;padding:12px;border:0;border-radius:10px;font:600 15px system-ui;cursor:pointer;margin-top:8px}}
.ok{{background:#0f766e;color:#fff}}.ko{{background:#eef2f2;color:#334}}b.t{{display:inline-block;background:#fef3c7;color:#92400e;border-radius:6px;padding:2px 8px;font-size:12px}}</style>
<main><b class="t">MODE TEST</b><h1>Paiement IAPME {html.escape(p.plan.capitalize())}</h1><p>{float(p.montant):,.2f} {html.escape(p.devise)} · {html.escape(p.cycle)}<br>Aucun argent réel n'est débité.</p>
<form method="post" action="/api/v1/billing/sandbox/{r}/ok"><button class="ok">Simuler un paiement réussi</button></form>
<form method="post" action="/api/v1/billing/sandbox/{r}/ko"><button class="ko">Simuler un échec</button></form></main></html>""")


@router.post("/sandbox/{reference}/{issue}")
def sandbox_confirmer(reference: str, issue: str, db: Session = Depends(get_db)):
    if issue not in ("ok", "ko"):
        raise HTTPException(404)
    p = FacturationService(db=db).confirmer_sandbox(reference, issue == "ok")
    if p is None:
        raise HTTPException(404, "Paiement introuvable.")
    return RedirectResponse(f"/?paiement={'ok' if issue == 'ok' else 'echec'}&ref={reference}", status_code=303)
