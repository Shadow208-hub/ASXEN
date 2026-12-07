"""Moteurs OCR locaux (aucun appel réseau, aucun token). Interface commune : `lire(image, langue) -> Lecture`."""
import logging
import shutil
import threading
from dataclasses import dataclass, field

from PIL import Image

log = logging.getLogger("iapme.ocr")

LANGS_TESSERACT = {"fr": "fra", "en": "eng", "es": "spa", "pt": "por", "ar": "ara", "de": "deu"}


@dataclass
class Lecture:
    texte: str
    confiance: float          # 0..1, moyenne des mots reconnus
    moteur: str
    lignes: list[str] = field(default_factory=list)


class MoteurIndisponible(RuntimeError):
    pass


# --------------------------------------------------------------------------- Tesseract
class MoteurTesseract:
    nom = "tesseract"
    _langs_installees: set[str] | None = None

    @classmethod
    def disponible(cls) -> bool:
        if shutil.which("tesseract") is None:
            return False
        try:
            import pytesseract  # noqa: F401
        except ImportError:
            return False
        return True

    @classmethod
    def _langs(cls, langue: str) -> str:
        import pytesseract
        if cls._langs_installees is None:
            try:
                cls._langs_installees = set(pytesseract.get_languages(config=""))
            except Exception:
                cls._langs_installees = {"eng"}
        voulues = [LANGS_TESSERACT.get(langue), "eng"]
        choisies = [l for i, l in enumerate(voulues) if l and l in cls._langs_installees and l not in voulues[:i]]
        return "+".join(choisies) or "eng"

    def lire(self, image: Image.Image, langue: str = "fr") -> Lecture:
        import pytesseract
        try:
            data = pytesseract.image_to_data(image, lang=self._langs(langue), config="--oem 1 --psm 6", output_type=pytesseract.Output.DICT)
        except pytesseract.TesseractNotFoundError as exc:
            raise MoteurIndisponible("Tesseract est introuvable sur ce serveur.") from exc
        lignes: dict[tuple, list[str]] = {}
        confs = []
        for i, mot in enumerate(data["text"]):
            mot = (mot or "").strip()
            if not mot:
                continue
            c = float(data["conf"][i])
            if c >= 0:
                confs.append(c)
            lignes.setdefault((data["block_num"][i], data["par_num"][i], data["line_num"][i]), []).append(mot)
        textes = [" ".join(v) for v in lignes.values()]
        return Lecture("\n".join(textes), (sum(confs) / len(confs) / 100) if confs else 0.0, self.nom, textes)


# --------------------------------------------------------------------------- RapidOCR (ONNX, pip uniquement)
class MoteurRapidOCR:
    nom = "rapidocr"
    _instance = None
    _verrou_init = threading.Lock()        # création unique du modèle
    _verrou_calcul = threading.Lock()      # l'instance ONNX n'est pas garantie thread-safe

    @classmethod
    def disponible(cls) -> bool:
        try:
            import rapidocr_onnxruntime  # noqa: F401
            return True
        except Exception:
            return False

    @classmethod
    def _moteur(cls):
        with cls._verrou_init:
            if cls._instance is None:
                from rapidocr_onnxruntime import RapidOCR
                cls._instance = RapidOCR()
            return cls._instance

    def lire(self, image: Image.Image, langue: str = "fr") -> Lecture:
        import numpy as np
        moteur = self._moteur()                      # verrous distincts : pas d'interblocage
        with self._verrou_calcul:
            resultat, _ = moteur(np.array(image.convert("RGB")))
        if not resultat:
            return Lecture("", 0.0, self.nom, [])
        # Regrouper les boîtes en lignes (même hauteur), puis ordonner de gauche à droite.
        boites = []
        for box, texte, conf in resultat:
            ys = [p[1] for p in box]
            xs = [p[0] for p in box]
            boites.append({"x0": min(xs), "x1": max(xs), "yc": (min(ys) + max(ys)) / 2, "h": max(ys) - min(ys), "t": str(texte), "c": float(conf)})
        boites.sort(key=lambda b: b["yc"])
        groupes: list[list[dict]] = []
        for b in boites:
            if groupes and abs(b["yc"] - groupes[-1][-1]["yc"]) <= max(6, 0.55 * min(b["h"], groupes[-1][-1]["h"])):
                groupes[-1].append(b)
            else:
                groupes.append([b])
        lignes = []
        for g in groupes:
            g.sort(key=lambda b: b["x0"])
            ligne = g[0]["t"]
            for prec, b in zip(g, g[1:]):
                ligne += ("  " if b["x0"] - prec["x1"] > 1.2 * max(prec["h"], 8) else " ") + b["t"]
            lignes.append(ligne)
        conf = sum(b["c"] for b in boites) / len(boites)
        return Lecture("\n".join(lignes), conf, self.nom, lignes)


MOTEURS = {"tesseract": MoteurTesseract, "rapidocr": MoteurRapidOCR}


def moteurs_disponibles() -> list[str]:
    return [nom for nom, cls in MOTEURS.items() if cls.disponible()]


def ordre_moteurs(preference: str = "auto") -> list:
    """Instances à essayer, dans l'ordre. `auto` : Tesseract d'abord (rapide sur texte imprimé), puis RapidOCR (meilleur sur photos)."""
    dispo = moteurs_disponibles()
    if not dispo:
        raise MoteurIndisponible("Aucun moteur OCR installé (installez `rapidocr-onnxruntime` ou Tesseract).")
    if preference in MOTEURS and preference in dispo:
        ordre = [preference] + [m for m in dispo if m != preference]
    else:
        ordre = [m for m in ("tesseract", "rapidocr") if m in dispo]
    return [MOTEURS[n]() for n in ordre]
