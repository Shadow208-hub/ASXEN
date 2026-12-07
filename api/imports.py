import tempfile
from pathlib import Path

import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile

from core.Config import settings
from core.dependencies import Ctx, require_gestion
from core.i18n_serveur import langue_de, traduire
from services import import_service
from services.import_service import ImportError_

router = APIRouter()


@router.post("/{entite}")
def importer(request: Request, entite: str, fichier: UploadFile = File(...), simulation: bool = Form(default=True), mapping: str | None = Form(default=None), ctx: Ctx = Depends(require_gestion)):
    """Importe produits ou clients depuis .xlsx/.csv. `simulation=true` renvoie l'aperçu et la correspondance des colonnes sans rien écrire."""
    if entite not in ("produits", "clients"):
        raise HTTPException(404, "Entité inconnue (produits ou clients).")
    ext = Path(fichier.filename or "").suffix.lower()
    if ext not in (".xlsx", ".xlsm", ".csv", ".txt"):
        raise HTTPException(415, "Formats acceptés : .xlsx, .xlsm, .csv")
    contenu = fichier.file.read(settings.MAX_UPLOAD_SIZE + 1)
    if len(contenu) > settings.MAX_UPLOAD_SIZE:
        raise HTTPException(413, "Fichier trop volumineux.")
    try:
        choix = json.loads(mapping) if mapping else None
    except ValueError as exc:
        raise HTTPException(422, "Correspondance de colonnes invalide.") from exc
    with tempfile.TemporaryDirectory() as tmp:
        chemin = Path(tmp) / f"import{ext}"
        chemin.write_bytes(contenu)
        try:
            rapport = import_service.apercu(entite, chemin, choix) if simulation else import_service.importer(ctx, entite, chemin, choix)
        except (ImportError_, ValueError, FileNotFoundError) as exc:
            raise HTTPException(422, str(exc)) from exc
    if isinstance(rapport.get("erreurs"), list):               # « Ligne 3 : … » dans la langue de l'interface
        langue = langue_de(request)
        rapport["erreurs"] = [traduire(e, langue) for e in rapport["erreurs"]]
    return rapport
