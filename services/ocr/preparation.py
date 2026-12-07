"""Préparation des documents : PDF (texte natif d'abord, OCR seulement si nécessaire) et images (rotation, contraste, redressement)."""
from dataclasses import dataclass
from pathlib import Path

import pymupdf as fitz  # PyMuPDF >= 1.24.3
from PIL import Image, ImageFilter, ImageOps, UnidentifiedImageError

EXTENSIONS_IMAGES = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp"}
TEXTE_NATIF_MIN = 40          # en dessous, la page est considérée comme un scan
DPI_PDF = 200
COTE_MAX = 2600
COTE_MIN = 1100


class DocumentIllisible(ValueError):
    pass


@dataclass
class Page:
    numero: int
    texte_natif: str | None = None      # PDF numérique : aucun OCR nécessaire
    image: Image.Image | None = None    # sinon, image à passer à l'OCR


def _redimensionner(img: Image.Image) -> Image.Image:
    plus_grand = max(img.size)
    if plus_grand > COTE_MAX:
        facteur = COTE_MAX / plus_grand
        return img.resize((int(img.width * facteur), int(img.height * facteur)), Image.LANCZOS)
    if plus_grand < COTE_MIN:       # petites photos : agrandir améliore nettement la reconnaissance
        facteur = min(2.5, COTE_MIN / plus_grand)
        return img.resize((int(img.width * facteur), int(img.height * facteur)), Image.LANCZOS)
    return img


def _angle_inclinaison(gris: Image.Image) -> float:
    """Estime l'inclinaison (±8°) en maximisant la variance du profil horizontal sur une version réduite."""
    import numpy as np
    petit = gris.copy()
    petit.thumbnail((700, 700))
    binaire = petit.point(lambda p: 0 if p < 150 else 255).convert("L")
    meilleur, score_max = 0.0, -1.0
    for angle in [a / 2 for a in range(-16, 17)]:
        tourne = binaire.rotate(angle, expand=False, fillcolor=255, resample=Image.BILINEAR)
        profil = (255 - np.asarray(tourne, dtype="float32")).sum(axis=1)
        score = float(profil.var())
        if score > score_max:
            meilleur, score_max = angle, score
    return meilleur


def ameliorer(img: Image.Image) -> Image.Image:
    img = ImageOps.exif_transpose(img)
    if img.mode in ("RGBA", "LA", "P"):
        fond = Image.new("RGB", img.size, "white")
        fond.paste(img.convert("RGBA"), mask=img.convert("RGBA").split()[-1])
        img = fond
    img = _redimensionner(img.convert("RGB"))
    gris = ImageOps.autocontrast(img.convert("L"), cutoff=1)
    angle = _angle_inclinaison(gris)
    if abs(angle) >= 0.5:
        gris = gris.rotate(angle, expand=True, fillcolor=255, resample=Image.BICUBIC)
    return gris.filter(ImageFilter.UnsharpMask(radius=1.2, percent=80, threshold=3))


def charger_pages(chemin: Path, pages_max: int) -> tuple[list[Page], int]:
    """Retourne (pages, nombre_total_de_pages)."""
    ext = chemin.suffix.lower()
    if ext in EXTENSIONS_IMAGES:
        try:
            with Image.open(chemin) as im:
                im.load()
                return [Page(1, image=ameliorer(im))], 1
        except (UnidentifiedImageError, OSError) as exc:
            raise DocumentIllisible("Image illisible ou corrompue.") from exc
    if ext == ".pdf":
        try:
            pdf = fitz.open(chemin)
        except Exception as exc:
            raise DocumentIllisible("PDF illisible ou corrompu.") from exc
        with pdf:
            if pdf.is_encrypted:
                raise DocumentIllisible("Le PDF est protégé par un mot de passe.")
            total = len(pdf)
            if total == 0:
                raise DocumentIllisible("Le PDF ne contient aucune page.")
            pages = []
            for i in range(min(total, pages_max)):
                page = pdf[i]
                texte = page.get_text("text", sort=True).strip()
                if len(texte) >= TEXTE_NATIF_MIN:
                    pages.append(Page(i + 1, texte_natif=texte))
                    continue
                zoom = DPI_PDF / 72
                pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), colorspace=fitz.csRGB, alpha=False)
                pages.append(Page(i + 1, image=ameliorer(Image.frombytes("RGB", (pix.width, pix.height), pix.samples))))
            return pages, total
    raise DocumentIllisible("Format non pris en charge pour l'OCR (PDF, PNG, JPG, WEBP, TIFF, BMP).")
