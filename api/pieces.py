from datetime import date

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from core.Config import settings
from core.dependencies import Ctx, get_ctx, require_gestion
from core.exceptions import ErreurCodee
from core.telephone import e164
from models.clients import Client
from models.piece import StatutPiece, TypePiece
from schemas.piece import EncaissementIn, PieceIn, PieceOut, PieceResume, PieceUpdate, VenteRapideIn
from models.whatsapp import MessageWhatsApp
from services import email_service, messages
from services import whatsapp_service as wa
from services.pdf_service import generer_pdf_piece
from services.piece_service import PieceError, PieceService
from ._outils import introuvable, liste

router = APIRouter()


def _svc(ctx: Ctx) -> PieceService:
    return PieceService(ctx)


def _ok(fn, *args, **kw):
    try:
        res = fn(*args, **kw)
    except PieceError as exc:
        raise HTTPException(422, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    if res is None:
        raise introuvable("Pièce")
    return res


@router.get("")
def lister(type_piece: TypePiece | None = None, statut: str | None = None, client_id: int | None = None, q: str | None = None, du: date | None = None, au: date | None = None,
           limite: int = Query(50, ge=1, le=200), decalage: int = Query(0, ge=0), ctx: Ctx = Depends(get_ctx)):
    try:
        pieces, total = _svc(ctx).lister(type_piece, statut, client_id, q, du, au, limite, decalage)
    except ValueError as exc:
        raise HTTPException(422, "Statut invalide.") from exc
    return liste([PieceResume.model_validate(p) for p in pieces], total)


@router.post("", response_model=PieceOut, status_code=201)
def creer(payload: PieceIn, ctx: Ctx = Depends(get_ctx)):
    return _ok(_svc(ctx).creer_piece, payload)


@router.post("/vente-rapide", response_model=PieceOut, status_code=201)
def vente_rapide(payload: VenteRapideIn, ctx: Ctx = Depends(get_ctx)):
    """Caisse : vente + stock + encaissement en une transaction ; rejouable sans doublon grâce à `cle_idempotence`."""
    try:
        piece, _ = _svc(ctx).vente_rapide(payload)
    except ValueError as exc:       # PieceError, stock insuffisant, devise inconnue…
        raise HTTPException(422, str(exc)) from exc
    return piece


@router.get("/{piece_id}", response_model=PieceOut)
def lire(piece_id: int, ctx: Ctx = Depends(get_ctx)):
    return _ok(_svc(ctx).get_piece_par_id, piece_id)


@router.patch("/{piece_id}", response_model=PieceOut)
def modifier(piece_id: int, payload: PieceUpdate, ctx: Ctx = Depends(get_ctx)):
    return _ok(_svc(ctx).modifier_piece, piece_id, payload)


@router.delete("/{piece_id}", status_code=204)
def supprimer(piece_id: int, ctx: Ctx = Depends(get_ctx)):
    try:
        ok = _svc(ctx).supprimer_brouillon(piece_id)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    if not ok:
        raise introuvable("Pièce")


@router.post("/{piece_id}/emettre", response_model=PieceOut)
def emettre(piece_id: int, ctx: Ctx = Depends(get_ctx)):
    return _ok(_svc(ctx).emettre, piece_id)


@router.post("/{piece_id}/accepter", response_model=PieceOut)
def accepter(piece_id: int, ctx: Ctx = Depends(get_ctx)):
    return _ok(_svc(ctx).decider_devis, piece_id, True)


@router.post("/{piece_id}/refuser", response_model=PieceOut)
def refuser(piece_id: int, ctx: Ctx = Depends(get_ctx)):
    return _ok(_svc(ctx).decider_devis, piece_id, False)


@router.post("/{piece_id}/convertir", response_model=PieceOut)
def convertir(piece_id: int, emettre: bool = False, ctx: Ctx = Depends(get_ctx)):
    return _ok(_svc(ctx).convertir_devis, piece_id, emettre)


@router.post("/{piece_id}/avoir", response_model=PieceOut, status_code=201)
def avoir(piece_id: int, ctx: Ctx = Depends(require_gestion)):
    return _ok(_svc(ctx).creer_avoir, piece_id)


@router.post("/{piece_id}/annuler", response_model=PieceOut)
def annuler(piece_id: int, ctx: Ctx = Depends(require_gestion)):
    return _ok(_svc(ctx).annuler, piece_id)


@router.post("/{piece_id}/encaissements", response_model=PieceOut, status_code=201)
def encaisser(piece_id: int, payload: EncaissementIn, ctx: Ctx = Depends(get_ctx)):
    return _ok(_svc(ctx).encaisser, piece_id, payload)


@router.delete("/{piece_id}/encaissements/{enc_id}", response_model=PieceOut)
def annuler_encaissement(piece_id: int, enc_id: int, ctx: Ctx = Depends(require_gestion)):
    return _ok(_svc(ctx).annuler_encaissement, piece_id, enc_id)


# --- documents sortants -------------------------------------------------------
def _url_publique(piece) -> str | None:
    return f"{settings.PUBLIC_URL.rstrip('/')}/p/{piece.jeton_public}" if piece.jeton_public and piece.statut != StatutPiece.BROUILLON else None


@router.get("/{piece_id}/pdf")
def pdf(piece_id: int, ctx: Ctx = Depends(get_ctx)):
    piece = _ok(_svc(ctx).get_piece_par_id, piece_id)
    client = ctx.db.get(Client, piece.client_id) if piece.client_id else None
    buf = generer_pdf_piece(piece, ctx.entreprise, client, marque=bool(ctx.limites.get("pdf_marque")))
    nom = (piece.numero or f"brouillon-{piece.id}").replace("/", "-")
    return StreamingResponse(buf, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{nom}.pdf"'})


@router.get("/{piece_id}/message")
def message(piece_id: int, genre: str = Query("envoi", pattern="^(envoi|relance)$"), ctx: Ctx = Depends(get_ctx)):
    """Texte prêt à envoyer (WhatsApp, SMS, e-mail) dans la langue de l'entreprise, généré localement."""
    piece = _ok(_svc(ctx).get_piece_par_id, piece_id)
    client = ctx.db.get(Client, piece.client_id) if piece.client_id else None
    tel = client.telephone if client else None
    return {"texte": messages.message(genre, piece, ctx.entreprise, _url_publique(piece)), "url": _url_publique(piece), "telephone": tel, "whatsapp_numero": e164(tel, ctx.entreprise.pays),
            "email": client.email if client else None, "whatsapp_api": wa.actif(), "whatsapp_modele": bool(wa.modele_pour(genre))}


class WhatsAppIn(BaseModel):
    genre: str = Field("envoi", pattern="^(envoi|relance)$")
    telephone: str | None = Field(None, max_length=40)
    texte: str | None = Field(None, max_length=3000)        # utilisé seulement sans modèle approuvé (message libre)


@router.post("/{piece_id}/whatsapp")
def envoyer_whatsapp(piece_id: int, corps: WhatsAppIn, ctx: Ctx = Depends(get_ctx)):
    """Envoie la facture / la relance par l'API officielle WhatsApp. Si elle n'est pas disponible, le code d'erreur permet à l'interface de proposer le lien wa.me."""
    svc = _svc(ctx)
    piece = _ok(svc.get_piece_par_id, piece_id)
    if piece.statut == StatutPiece.BROUILLON:
        raise HTTPException(422, "Émettez la pièce avant de l'envoyer.")
    client = ctx.db.get(Client, piece.client_id) if piece.client_id else None
    try:
        msg = wa.envoyer_piece(ctx.db, entreprise=ctx.entreprise, utilisateur=ctx.user, piece=piece, client=client, genre=corps.genre, telephone=corps.telephone, texte=corps.texte, url=_url_publique(piece))
    except wa.ErreurWhatsApp as exc:
        raise ErreurCodee(exc.http, exc.message, exc.code, repli=exc.code in wa.CODES_REPLI) from exc
    if corps.genre == "relance":
        svc.enregistrer_relance(piece)
    return {"envoye": True, "mode": msg.mode, "statut": msg.statut, "destinataire": msg.destinataire}


@router.get("/{piece_id}/messages-whatsapp")
def messages_whatsapp(piece_id: int, ctx: Ctx = Depends(get_ctx)):
    piece = _ok(_svc(ctx).get_piece_par_id, piece_id)
    lignes = ctx.db.execute(select(MessageWhatsApp).where(MessageWhatsApp.entreprise_id == ctx.entreprise.id, MessageWhatsApp.piece_id == piece.id).order_by(MessageWhatsApp.id.desc()).limit(10)).scalars()
    return [{"id": m.id, "genre": m.genre, "mode": m.mode, "statut": m.statut, "erreur": m.erreur, "date": m.created_at, "destinataire": m.destinataire} for m in lignes]


@router.post("/{piece_id}/envoyer-email")
def envoyer_email(piece_id: int, genre: str = Query("envoi", pattern="^(envoi|relance)$"), taches: BackgroundTasks = None, ctx: Ctx = Depends(get_ctx)):
    piece = _ok(_svc(ctx).get_piece_par_id, piece_id)
    if piece.statut == StatutPiece.BROUILLON:
        raise HTTPException(422, "Émettez la pièce avant de l'envoyer.")
    client = ctx.db.get(Client, piece.client_id) if piece.client_id else None
    if client is None or not client.email:
        raise HTTPException(422, "Ce client n'a pas d'adresse e-mail.")
    if not email_service.configure():
        raise HTTPException(503, "L'envoi d'e-mails n'est pas configuré sur ce serveur (SMTP). Utilisez le lien ou WhatsApp.")
    pdf_buf = generer_pdf_piece(piece, ctx.entreprise, client, marque=bool(ctx.limites.get("pdf_marque")))
    sujet = f"{ctx.entreprise.nom} — {piece.numero}"
    taches.add_task(email_service.envoyer, client.email, sujet, messages.message(genre, piece, ctx.entreprise, _url_publique(piece)), [(f"{piece.numero}.pdf", pdf_buf.getvalue(), "application/pdf")])
    if genre == "relance":
        _svc(ctx).enregistrer_relance(piece)
    return {"envoye": True}


@router.post("/{piece_id}/relance")
def noter_relance(piece_id: int, ctx: Ctx = Depends(get_ctx)):
    """Enregistre qu'une relance a été faite (ex. via WhatsApp) pour garder l'historique."""
    svc = _svc(ctx)
    piece = _ok(svc.get_piece_par_id, piece_id)
    svc.enregistrer_relance(piece)
    return {"nb_relances": piece.nb_relances}
