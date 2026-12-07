"""Complète l'extraction OCR avec un modèle — uniquement pour les champs manquants, sur un texte compact, avec cache."""
import json
import re
from datetime import date

from core.dependencies import Ctx
from core.Config import settings
from services.ia import fournisseur as llm
from services.ia.budget import BudgetIA, empreinte
from services.ocr.analyse import norm

MOTS_CLES = ("total", "ttc", "tva", "vat", "date", "net a payer", "amount", "montant", "facture", "invoice", "ticket")

SYSTEME = ("Tu extrais des champs d'un ticket ou d'une facture à partir de son texte OCR. "
           "Réponds uniquement par un objet JSON. Mets null si le champ est absent. Ne devine pas.")


def texte_compact(texte: str, limite: int) -> str:
    """Réduit le texte au strict utile : en-tête, lignes clés (totaux, dates), pied. Moins de tokens envoyés."""
    lignes = [re.sub(r"\s{2,}", " ", l).strip() for l in texte.splitlines() if l.strip()]
    if sum(len(l) + 1 for l in lignes) <= limite:
        return "\n".join(lignes)
    garde = set(range(min(8, len(lignes)))) | set(range(max(0, len(lignes) - 6), len(lignes)))
    garde |= {i for i, l in enumerate(lignes) if any(m in norm(l) for m in MOTS_CLES)}
    sortie, taille = [], 0
    for i in sorted(garde):
        if taille + len(lignes[i]) + 1 > limite:
            break
        sortie.append(lignes[i])
        taille += len(lignes[i]) + 1
    return "\n".join(sortie)


def _nombre(v):
    try:
        x = float(str(v).replace(" ", "").replace(",", "."))
        return x if x > 0 else None
    except (TypeError, ValueError):
        return None


def completer_extraction(ctx: Ctx, texte: str, donnees: dict) -> tuple[dict, int, bool]:
    """Retourne (donnees_completees, tokens_consommes, depuis_cache). Ne touche pas aux champs déjà trouvés par les règles."""
    manquants = list(donnees.get("champs_manquants", []))
    if not manquants or not llm.disponible():
        return donnees, 0, False
    budget = BudgetIA(ctx)
    compact = texte_compact(texte, settings.IA_MAX_INPUT_CHARS)
    cle = empreinte("extraction", compact, ",".join(manquants))
    brut = budget.depuis_cache(cle)
    tokens, cache = 0, brut is not None
    if brut is None:
        budget.autoriser()
        champs = ", ".join({"total_ttc": "total_ttc (nombre)", "date": "date (AAAA-MM-JJ)", "fournisseur": "fournisseur (nom du commerçant)"}[m] for m in manquants)
        rep = llm.completer(SYSTEME, f"Champs : {champs}\n---\n{compact}", max_tokens=120, json_mode=True)
        budget.enregistrer(rep)
        budget.memoriser(cle, rep.texte)
        brut, tokens = rep.texte, rep.tokens_entree + rep.tokens_sortie
    try:
        extrait = json.loads(re.search(r"\{.*\}", brut, re.S).group())
    except (AttributeError, ValueError):
        return donnees, tokens, cache
    sortie = dict(donnees)
    sources = dict(sortie.get("sources", {}))
    if "total_ttc" in manquants and _nombre(extrait.get("total_ttc")):
        sortie["total_ttc"], sources["total_ttc"] = _nombre(extrait["total_ttc"]), "ia"
    if "date" in manquants and isinstance(extrait.get("date"), str):
        try:
            j = date.fromisoformat(extrait["date"][:10])
            if 2000 <= j.year <= date.today().year + 1:
                sortie["date"], sources["date"] = j.isoformat(), "ia"
        except ValueError:
            pass
    if "fournisseur" in manquants and isinstance(extrait.get("fournisseur"), str) and extrait["fournisseur"].strip():
        sortie["fournisseur"], sources["fournisseur"] = extrait["fournisseur"].strip()[:150], "ia"
    sortie["sources"] = sources
    sortie["champs_manquants"] = [c for c in ("total_ttc", "date", "fournisseur") if sortie.get(c) is None]
    sortie["ia"] = True
    sortie["confiance"] = round(min(1.0, donnees.get("confiance", 0) + 0.15 * (len(manquants) - len(sortie["champs_manquants"]))), 2)
    return sortie, tokens, cache
