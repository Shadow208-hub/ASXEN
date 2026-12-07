"""Langue des réponses d'erreur : l'interface envoie `Accept-Language` (fr, en, es, pt) ; le serveur traduit les messages du catalogue `messages_i18n`.

Le français reste la langue source et le repli : un message inconnu est renvoyé tel quel, jamais une erreur.
"""
import re

from fastapi import Request

from core.messages_i18n import CHAMP_DEFAUT, CRITERES_MDP, DEBUT_MDP, GABARIT_QUOTA, LIBELLES_QUOTA, MESSAGES

LANGUES = ("fr", "en", "es", "pt")
_INDEX = {"en": 1, "es": 2, "pt": 3}


def langue_de(request: Request | None) -> str:
    """Langue demandée par l'en-tête `Accept-Language` (la mieux classée parmi fr/en/es/pt), français par défaut."""
    brut = request.headers.get("accept-language", "") if request is not None else ""
    choix: list[tuple[float, int, str]] = []
    for rang, morceau in enumerate(brut.split(",")[:12]):
        code, _, params = morceau.strip().partition(";")
        base = code.strip().lower().split("-")[0]
        if base not in LANGUES:
            continue
        q = 1.0
        m = re.search(r"q=([0-9.]+)", params)
        if m:
            try:
                q = float(m.group(1))
            except ValueError:
                q = 0.0
        if q > 0:
            choix.append((-q, rang, base))
    return min(choix)[2] if choix else "fr"


def _modele(cle: str) -> re.Pattern:
    parties = cle.split("{}")
    return re.compile("^" + "(.*?)".join(re.escape(p) for p in parties) + "$", re.DOTALL)


_EXACTS: dict[str, tuple[str, str, str]] = {}
_MODELES: list[tuple[re.Pattern, int, tuple[str, str, str]]] = []
for _fr, _en, _es, _pt in MESSAGES:
    if "{}" in _fr:
        _MODELES.append((_modele(_fr), len(_fr.replace("{}", "")), (_en, _es, _pt)))
    else:
        _EXACTS[_fr] = (_en, _es, _pt)
_MODELES.sort(key=lambda x: -x[1])            # le modèle le plus précis d'abord (« … pour « A » dans l'entrepôt « B » » avant « … pour « A » »)
_QUOTA = re.compile(r"^Limite atteinte : (.*?) (" + "|".join(re.escape(k) for k in LIBELLES_QUOTA) + r") avec votre plan\.$", re.DOTALL)
_LIGNE = re.compile(r"^Ligne (\d+) : (.*)$", re.DOTALL)


def traduire(message, langue: str):
    """Traduit un message d'erreur français vers `langue` ; renvoie le message inchangé s'il n'est pas dans le catalogue."""
    if langue not in _INDEX or not isinstance(message, str) or not message:
        return message
    i = _INDEX[langue] - 1
    if message in _EXACTS:
        return _EXACTS[message][i]
    m = _LIGNE.match(message)                  # rapport d'import : « Ligne 3 : <erreur> »
    if m:
        return MESSAGES_LIGNE[langue].format(m.group(1), traduire(m.group(2), langue))
    m = _QUOTA.match(message)
    if m:
        return GABARIT_QUOTA[i].format(m.group(1), LIBELLES_QUOTA[m.group(2)][i])
    for motif, _, trads in _MODELES:
        m = motif.match(message)
        if m:
            return trads[i].format(*m.groups())
    return message


MESSAGES_LIGNE = {"en": "Line {0}: {1}", "es": "Línea {0}: {1}", "pt": "Linha {0}: {1}"}


def message_mot_de_passe(criteres: list[str], langue: str, defaut: str) -> str:
    """« Mot de passe trop faible : … » dans la langue demandée, composé à partir des codes de règles."""
    if langue not in _INDEX:
        return defaut
    i = _INDEX[langue] - 1
    try:
        return DEBUT_MDP[i] + ", ".join(CRITERES_MDP[c][i] for c in criteres) + "."
    except KeyError:
        return defaut


def champ_defaut(langue: str) -> str:
    return CHAMP_DEFAUT.get(langue, CHAMP_DEFAUT["fr"])
