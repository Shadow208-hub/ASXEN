"""Webhook WhatsApp (Meta) : vérification de l'abonnement et statuts des messages. Public, mais chaque appel est authentifié (jeton de vérification / signature HMAC)."""
import hmac
import json
import logging
import re

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from core.Config import settings
from core.database import get_db
from services import whatsapp_service as wa

router = APIRouter()
log = logging.getLogger("iapme.whatsapp")


@router.get("/webhook", response_class=PlainTextResponse)
def verifier_abonnement(request: Request):
    """Appelé par Meta à l'enregistrement du webhook : renvoie `hub.challenge` si le jeton de vérification correspond."""
    p = request.query_params
    attendu = settings.WHATSAPP_VERIFY_TOKEN
    if not attendu or p.get("hub.mode") != "subscribe" or not hmac.compare_digest(p.get("hub.verify_token", ""), attendu):
        raise HTTPException(403, "Jeton de vérification invalide.")
    challenge = p.get("hub.challenge", "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", challenge):
        raise HTTPException(400, "Paramètre hub.challenge invalide.")
    return challenge


@router.post("/webhook")
async def recevoir(request: Request, db: Session = Depends(get_db)):
    if not settings.WHATSAPP_APP_SECRET:
        raise HTTPException(503, "Webhook WhatsApp non configuré (WHATSAPP_APP_SECRET).")
    corps = await request.body()
    if len(corps) > 2_000_000:
        raise HTTPException(413, "Corps trop volumineux.")
    if not wa.signature_valide(corps, request.headers.get("x-hub-signature-256")):
        log.warning("Webhook WhatsApp rejeté : signature invalide")
        raise HTTPException(400, "Signature invalide.")
    try:
        charge = json.loads(corps)
    except ValueError as exc:
        raise HTTPException(400, "JSON invalide.") from exc
    return {"mis_a_jour": wa.traiter_statuts(db, charge)}
