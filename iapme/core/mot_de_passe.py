"""Politique de mot de passe : 8 à 16 caractères, avec minuscule, majuscule, chiffre et symbole.

Les mêmes règles sont appliquées dans le navigateur (static/js/mdp.js) pour l'indicateur de force ; le serveur reste l'autorité.
Les vecteurs de test communs sont dans tests/vecteurs_mdp.json (vérifiés par pytest ET par scripts/verifier_mdp.mjs).
"""
import re

MIN, MAX = 8, 16

# Mots de passe très courants (comparés une fois les chiffres, symboles et espaces retirés : « Password1! » → « password »).
BASES_COURANTES = frozenset({
    "password", "motdepasse", "passw", "azerty", "azertyuiop", "qwerty", "qwertyuiop", "iloveyou", "welcome", "bienvenue", "admin", "administrateur", "administrator",
    "letmein", "monkey", "dragon", "football", "soleil", "doudou", "chouchou", "marseille", "bonjour", "bonsoir", "abcdef", "abcdefgh", "secret", "master",
    "iapme", "cameroun", "cameroon", "douala", "yaounde", "afrique", "africa", "senegal", "abidjan", "dakar", "changeme", "default", "login", "test", "motdepass",
})
SUITES = ("0123456789", "abcdefghijklmnopqrstuvwxyz", "azertyuiop", "qsdfghjklm", "wxcvbn", "qwertyuiop", "asdfghjkl", "zxcvbnm")
_TRIPLE = re.compile(r"(.)\1\1")


def _suite_evidente(s: str) -> bool:
    bas = s.lower()
    for i in range(len(bas) - 3):
        fenetre = bas[i:i + 4]
        if any(fenetre in suite or fenetre[::-1] in suite for suite in SUITES):
            return True
    return False


def criteres_manquants(mdp: str, *, email: str = "", noms: tuple[str, ...] | list[str] = ()) -> list[str]:
    """Codes des règles non respectées (liste vide = mot de passe accepté)."""
    manque: list[str] = []
    n = len(mdp)
    if n < MIN:
        manque.append("longueur_min")
    if n > MAX:
        manque.append("longueur_max")
    if not any(c.islower() for c in mdp):
        manque.append("minuscule")
    if not any(c.isupper() for c in mdp):
        manque.append("majuscule")
    if not any(c in "0123456789" for c in mdp):
        manque.append("chiffre")
    if not any((not c.isalnum()) and (not c.isspace()) for c in mdp):
        manque.append("symbole")
    if any(c.isspace() for c in mdp):
        manque.append("espace")
    bas = mdp.lower()
    if re.sub(r"[^a-z]+", "", bas) in BASES_COURANTES:
        manque.append("courant")
    local = (email or "").split("@")[0].lower()
    morceaux = [local, *re.split(r"[^a-z0-9]+", local)]                # « brando.tatsa » → « brando.tatsa », « brando », « tatsa »
    mots = [m.lower() for n in noms for m in re.split(r"[\s\-_'’.]+", n or "") if len(m) >= 3]
    if any(len(m) >= 4 and m in bas for m in morceaux) or any(m in bas for m in mots):
        manque.append("personnel")
    if _TRIPLE.search(bas) or _suite_evidente(mdp):
        manque.append("suite")
    return manque


MESSAGES = {
    "longueur_min": f"au moins {MIN} caractères", "longueur_max": f"{MAX} caractères au maximum", "minuscule": "une minuscule", "majuscule": "une majuscule",
    "chiffre": "un chiffre", "symbole": "un symbole (! @ # $ % …)", "espace": "aucun espace", "courant": "un mot de passe moins courant",
    "personnel": "sans votre nom ni votre e-mail", "suite": "sans suite évidente (1234, aaa, azer…)",
}


def message_erreur(manque: list[str]) -> str:
    return "Mot de passe trop faible : " + ", ".join(MESSAGES[c] for c in manque) + "."


def exiger_politique(mdp: str, *, email: str, noms: tuple[str, ...] | list[str] = ()) -> None:
    """Lève MotDePasseFaibleException (422 + liste des règles manquantes) si le mot de passe est hors politique."""
    manque = criteres_manquants(mdp, email=email, noms=noms)
    if manque:
        from core.exceptions import MotDePasseFaibleException
        raise MotDePasseFaibleException(manque)
