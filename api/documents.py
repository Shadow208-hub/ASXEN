"""Documents scannés : téléversement → OCR local → extraction par règles → (IA seulement si nécessaire) → dépense."""
import hashlib
import logging
import secrets
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import select

from core.Config import settings
from core.dependencies import Ctx, get_ctx
from core.exceptions import PlanLimitException
from core.security import security
from models.document import Document, Typedoc, TypeFormat
from schemas.depense import DepenseIn, DepenseOut, DocumentOut
from services.depense_service import DepenseService
from services.ia import extracteur, fournisseur as llm
from services.ocr.moteurs import MoteurIndisponible, moteurs_disponibles
from services.ocr.pipeline import analyser_fichier
from services.ocr.preparation import DocumentIllisible
from services.usage_service import UsageService
from ._outils import introuvable, liste

router = APIRouter()
log = logging.getLogger("iapme.documents")
EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp"}
SIGNATURES = {b"%PDF": ".pdf", b"\x89PNG": ".png", b"\xff\xd8\xff": ".jpg", b"RIFF": ".webp", b"II*\x00": ".tif", b"MM\x00*": ".tif", b"BM": ".bmp"}


def _extension_reelle(contenu: bytes) -> str | None:
    """On se fie au contenu (signature), pas au nom envoyé par le navigateur."""
    for sig, ext in SIGNATURES.items():
        if contenu.startswith(sig):
            return ext
    return None


def _sortie(doc: Document, deja: bool = False) -> DocumentOut:
    o = DocumentOut.model_validate(doc)
    o.deja_traite = deja
    return o


@router.get("/moteurs")
def moteurs(ctx: Ctx = Depends(get_ctx)):
    return {"ocr": moteurs_disponibles(), "ia_activee": llm.disponible(), "seuil_confiance": settings.OCR_CONFIDENCE_THRESHOLD}


@router.get("")
def lister(limite: int = Query(30, ge=1, le=100), decalage: int = Query(0, ge=0), ctx: Ctx = Depends(get_ctx)):
    docs = ctx.db.execute(select(Document).where(Document.entreprise_id == ctx.entreprise.id).order_by(Document.id.desc()).limit(limite).offset(decalage)).scalars().all()
    return liste([_sortie(d) for d in docs], len(docs))


@router.post("", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
def televerser(fichier: UploadFile = File(...), type_document: Typedoc = Form(default=Typedoc.TICKET), ctx: Ctx = Depends(get_ctx)):
    """Dépose un ticket / une facture (PDF ou photo) et l'analyse immédiatement, sans appel IA dans la grande majorité des cas."""
    contenu = fichier.file.read(settings.MAX_UPLOAD_SIZE + 1)
    if not contenu:
        raise HTTPException(400, "Le fichier est vide.")
    if len(contenu) > settings.MAX_UPLOAD_SIZE:
        raise HTTPException(413, f"Fichier trop volumineux (maximum {settings.MAX_UPLOAD_SIZE // 1024 // 1024} Mo).")
    ext = _extension_reelle(contenu)
    if ext is None or Path(fichier.filename or "x").suffix.lower() not in EXTENSIONS:
        raise HTTPException(415, "Format non pris en charge : PDF, PNG, JPG, WEBP, TIFF ou BMP.")

    empreinte = hashlib.sha256(contenu).hexdigest()
    existant = ctx.db.execute(select(Document).where(Document.entreprise_id == ctx.entreprise.id, Document.hash_sha256 == empreinte)).scalar_one_or_none()
    if existant is not None and existant.statut_traitement == "traite":
        return _sortie(existant, deja=True)            # même fichier : résultat en cache, aucun traitement

    usage = UsageService(ctx.db, ctx.entreprise.id)
    usage.verifier(ctx.limites, "ocr_pages_mois")
    dossier = settings.upload_dir / str(ctx.entreprise.id)
    dossier.mkdir(parents=True, exist_ok=True)
    chemin = dossier / security.random_filename(ext)
    chemin.write_bytes(contenu)
    formats = {".pdf": TypeFormat.PDF, ".png": TypeFormat.PNG, ".jpg": TypeFormat.JPG, ".webp": TypeFormat.WEBP}
    doc = existant or Document(entreprise_id=ctx.entreprise.id, utilisateur_id=ctx.user.id, nom=(fichier.filename or "document")[:255], type_document=type_document,
                               format=formats.get(ext, TypeFormat.AUTRE), chemin_fichier=str(chemin), taille=len(contenu), hash_sha256=empreinte)
    doc.chemin_fichier = str(chemin)
    ctx.db.add(doc)
    ctx.db.flush()
    try:
        r = analyser_fichier(chemin, langue=ctx.entreprise.langue, devise=ctx.entreprise.devise, pays=ctx.entreprise.pays)
    except (DocumentIllisible, MoteurIndisponible) as exc:
        doc.statut_traitement, doc.erreur = "erreur", str(exc)[:255]
        ctx.db.commit()
        raise HTTPException(422 if isinstance(exc, DocumentIllisible) else 503, str(exc)) from exc
    donnees, tokens_ia, avertissement = r.donnees, 0, None
    if donnees["champs_manquants"] and donnees["confiance"] < settings.OCR_CONFIDENCE_THRESHOLD:
        try:
            donnees, tokens_ia, _ = extracteur.completer_extraction(ctx, r.texte, donnees)
        except PlanLimitException:
            avertissement = "Quota IA atteint : complétez les champs manquants à la main."
        except llm.IAIndisponible:
            avertissement = "L'IA est indisponible : complétez les champs manquants à la main."
    if avertissement:
        donnees = {**donnees, "avertissement": avertissement}
    doc.texte_ocr, doc.moteur_ocr, doc.pages, doc.confiance = r.texte, r.moteur, r.pages, donnees["confiance"]
    doc.donnees_extraites, doc.ia_utilisee, doc.tokens_ia = donnees, bool(donnees.get("ia")), tokens_ia
    doc.statut_traitement, doc.erreur = "traite", None
    estimation = llm.estimer_tokens(r.texte) + 150
    usage.ajouter(ocr_documents=1, ocr_pages=r.pages_ocr, ocr_sans_ia=0 if doc.ia_utilisee else 1, ia_tokens_evites=max(0, estimation - (tokens_ia if doc.ia_utilisee else 0)))
    ctx.journaliser("document.analyse", "document", doc.id, f"{r.moteur} {donnees['confiance']}")
    ctx.db.commit()
    return _sortie(doc)


@router.get("/{document_id}", response_model=DocumentOut)
def lire(document_id: int, ctx: Ctx = Depends(get_ctx)):
    doc = ctx.db.execute(select(Document).where(Document.id == document_id, Document.entreprise_id == ctx.entreprise.id)).scalar_one_or_none()
    if doc is None:
        raise introuvable("Document")
    return doc


@router.get("/{document_id}/texte")
def texte(document_id: int, ctx: Ctx = Depends(get_ctx)):
    doc = ctx.db.execute(select(Document).where(Document.id == document_id, Document.entreprise_id == ctx.entreprise.id)).scalar_one_or_none()
    if doc is None:
        raise introuvable("Document")
    return {"texte": doc.texte_ocr or ""}


@router.post("/{document_id}/ia", response_model=DocumentOut)
def completer_avec_ia(document_id: int, ctx: Ctx = Depends(get_ctx)):
    """Demande explicite : compléter les champs manquants avec le modèle (texte compact, cache, quota)."""
    doc = ctx.db.execute(select(Document).where(Document.id == document_id, Document.entreprise_id == ctx.entreprise.id)).scalar_one_or_none()
    if doc is None or not doc.texte_ocr:
        raise introuvable("Document")
    if not llm.disponible():
        raise HTTPException(503, "L'IA n'est pas activée sur ce serveur.")
    try:
        donnees, tokens, _ = extracteur.completer_extraction(ctx, doc.texte_ocr, doc.donnees_extraites or {})
    except llm.IAIndisponible as exc:
        raise HTTPException(503, str(exc)) from exc
    doc.donnees_extraites, doc.ia_utilisee, doc.tokens_ia = donnees, True, doc.tokens_ia + tokens
    doc.confiance = donnees.get("confiance")
    ctx.db.commit()
    return doc


@router.post("/{document_id}/depense", response_model=DepenseOut, status_code=201)
def creer_depense(document_id: int, payload: DepenseIn, ctx: Ctx = Depends(get_ctx)):
    """Crée la dépense à partir des champs (éventuellement corrigés par l'utilisateur) et la rattache au document."""
    doc = ctx.db.execute(select(Document).where(Document.id == document_id, Document.entreprise_id == ctx.entreprise.id)).scalar_one_or_none()
    if doc is None:
        raise introuvable("Document")
    donnees = payload.model_dump()
    donnees.update(document_id=doc.id, source="ocr+ia" if doc.ia_utilisee else "ocr", confiance=doc.confiance)
    try:
        return DepenseService(ctx.db, ctx.entreprise.id).creer_depense(ctx, donnees)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.delete("/{document_id}", status_code=204)
def supprimer(document_id: int, ctx: Ctx = Depends(get_ctx)):
    doc = ctx.db.execute(select(Document).where(Document.id == document_id, Document.entreprise_id == ctx.entreprise.id)).scalar_one_or_none()
    if doc is None:
        raise introuvable("Document")
    Path(doc.chemin_fichier).unlink(missing_ok=True)
    ctx.db.delete(doc)
    ctx.db.commit()
