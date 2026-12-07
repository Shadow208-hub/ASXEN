"""Pipeline OCR local : PDF numérique → texte natif ; sinon OCR (Tesseract / RapidOCR) → analyse par règles → score.

Le résultat est mis en cache en base (empreinte SHA-256) : un même fichier n'est jamais retraité.
"""
import logging
from dataclasses import dataclass, field
from pathlib import Path

from core.Config import settings
from services.ocr import analyse
from services.ocr.moteurs import Lecture, MoteurIndisponible, ordre_moteurs
from services.ocr.preparation import DocumentIllisible, Page, charger_pages

log = logging.getLogger("iapme.ocr")


@dataclass
class ResultatAnalyse:
    texte: str
    pages: int
    pages_ocr: int            # pages réellement passées à l'OCR (consomment le quota)
    pages_natives: int        # pages PDF numériques : lecture directe, gratuite
    moteur: str
    confiance_ocr: float
    donnees: dict
    essais: list[str] = field(default_factory=list)


def _lire_pages(pages: list[Page], moteur, langue: str) -> tuple[str, float, int]:
    morceaux, confs, n_ocr = [], [], 0
    for p in pages:
        if p.texte_natif is not None:
            morceaux.append(p.texte_natif)
            confs.append(0.99)
        else:
            lec: Lecture = moteur.lire(p.image, langue)
            n_ocr += 1
            morceaux.append(lec.texte)
            confs.append(lec.confiance)
    return "\n\n".join(m for m in morceaux if m), (sum(confs) / len(confs) if confs else 0.0), n_ocr


def analyser_fichier(chemin: str | Path, *, langue: str = "fr", devise: str = "EUR", pays: str = "FR") -> ResultatAnalyse:
    chemin = Path(chemin)
    pages, total_pages = charger_pages(chemin, settings.OCR_MAX_PAGES)
    pages_natives = sum(1 for p in pages if p.texte_natif is not None)
    besoin_ocr = pages_natives < len(pages)
    essais, meilleur = [], None

    candidats = ordre_moteurs(settings.OCR_ENGINE) if besoin_ocr else [None]
    for moteur in candidats:
        nom = moteur.nom if moteur else "texte-natif"
        try:
            texte, conf, n_ocr = _lire_pages(pages, moteur, langue)
        except MoteurIndisponible as exc:
            essais.append(f"{nom}: indisponible")
            log.warning("%s", exc)
            continue
        except Exception as exc:  # un moteur défaillant ne doit pas bloquer l'autre
            essais.append(f"{nom}: erreur")
            log.exception("Moteur OCR %s en erreur : %s", nom, exc)
            continue
        if not texte.strip():
            essais.append(f"{nom}: vide")
            continue
        donnees = analyse.analyser_texte(texte, devise=devise, pays=pays, confiance_ocr=conf)
        essais.append(f"{nom}: {donnees['confiance']}")
        res = ResultatAnalyse(texte, total_pages, n_ocr, pages_natives, nom, conf, donnees)
        if meilleur is None or donnees["confiance"] > meilleur.donnees["confiance"]:
            meilleur = res
        if donnees["confiance"] >= settings.OCR_CONFIDENCE_THRESHOLD:
            break        # assez fiable : on ne gaspille pas de CPU sur un second moteur
    if meilleur is None:
        raise DocumentIllisible("Aucun texte n'a pu être lu dans ce document.")
    meilleur.essais = essais
    if total_pages > len(pages):
        meilleur.donnees["avertissement"] = f"Seules les {len(pages)} premières pages sur {total_pages} ont été analysées."
    return meilleur
