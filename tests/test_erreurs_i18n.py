"""Messages d'erreur du serveur traduits (fr/en/es/pt) selon `Accept-Language`.

Le test de couverture lit le code source : tout message d'erreur ajouté plus tard sans traduction fait échouer la suite.
"""
import ast
import re
from pathlib import Path

import pytest

from core.i18n_serveur import champ_defaut, langue_de, message_mot_de_passe, traduire
from core.messages_i18n import CRITERES_MDP, LIBELLES_QUOTA, MESSAGES
from tests.conftest import API, produit

RACINE = Path(__file__).resolve().parents[1]


class _Req:
    def __init__(self, entete):
        self.headers = {"accept-language": entete}


@pytest.mark.parametrize("entete,attendu", [
    ("en-US,en;q=0.9,fr;q=0.8", "en"), ("fr-FR,fr;q=0.9", "fr"), ("pt-BR", "pt"), ("es;q=0.4,en;q=0.9", "en"),
    ("de-DE,de;q=0.9", "fr"), ("*", "fr"), ("", "fr"), ("xx;q=abc,en", "en"), ("en;q=0,es", "es"),
])
def test_langue_de_l_en_tete(entete, attendu):
    assert langue_de(_Req(entete)) == attendu
    assert langue_de(None) == "fr"


def test_traduction_exacte_modele_et_repli():
    assert traduire("E-mail ou mot de passe incorrect.", "en") == "Incorrect email or password."
    assert traduire("E-mail ou mot de passe incorrect.", "fr") == "E-mail ou mot de passe incorrect."
    assert traduire("Stock insuffisant pour « Riz » (disponible : 3).", "es") == "Stock insuficiente para «Riz» (disponible: 3)."
    # le modèle le plus précis gagne : « … pour « A » dans l'entrepôt « B » » ne doit pas être pris pour « … pour « A » »
    assert traduire("Stock insuffisant pour « Riz » dans l'entrepôt « Douala » (disponible : 3).", "en") == "Insufficient stock for “Riz” in warehouse “Douala” (available: 3)."
    assert traduire("Limite atteinte : 50 produits avec votre plan.", "pt") == "Limite atingido: 50 produtos no seu plano."
    assert traduire("Ligne 3 : Montant invalide : abc", "en") == "Line 3: Invalid amount: abc"
    assert traduire("MTN MoMo a refusé la demande (E1). Vérifiez le numéro MTN saisi.", "en") == "MTN MoMo refused the request (E1). Check the MTN number entered."
    assert traduire("MTN MoMo a refusé la demande. Vérifiez le numéro MTN saisi.", "en") == "MTN MoMo refused the request. Check the MTN number entered."
    assert traduire("Message qui n'existe pas", "en") == "Message qui n'existe pas"      # repli français, jamais d'erreur
    assert traduire("Client introuvable.", "xx") == "Client introuvable."
    assert traduire(None, "en") is None and traduire({"a": 1}, "en") == {"a": 1}


def test_valeur_variable_jamais_interpretee():
    """Une valeur saisie par l'utilisateur contenant des accolades ne doit ni planter ni être évaluée."""
    assert traduire("Stock insuffisant pour « {0}{x} » (disponible : {1}).", "en") == "Insufficient stock for “{0}{x}” (available: {1})."
    assert traduire("Montant invalide : {__class__}", "es") == "Importe no válido: {__class__}"


def test_message_mot_de_passe_compose_depuis_les_codes():
    m = message_mot_de_passe(["longueur_min", "symbole"], "en", "x")
    assert m == "Password too weak: at least 8 characters, a symbol (! @ # $ % …)."
    assert message_mot_de_passe(["longueur_min"], "fr", "défaut") == "défaut"
    assert message_mot_de_passe(["inconnu"], "pt", "défaut") == "défaut"
    assert champ_defaut("en") == "request" and champ_defaut("xx") == "requête"


def test_catalogue_coherent():
    vus = set()
    for fr, *trads in MESSAGES:
        assert fr not in vus, f"doublon : {fr}"
        vus.add(fr)
        n = fr.count("{}")
        for lang, t in zip(("en", "es", "pt"), trads):
            assert t.strip() and t != fr, f"traduction {lang} vide ou identique : {fr}"
            assert sorted(set(re.findall(r"\{(\d+)\}", t))) == [str(i) for i in range(n)], f"variables {lang} incohérentes : {fr} → {t}"
            assert "{}" not in t
    for cle in CRITERES_MDP:
        assert cle in __import__("core.mot_de_passe", fromlist=["MESSAGES"]).MESSAGES


# ------------------------------------------------------------------ couverture : chaque message levé par le code est traduit
_CLASSES = {"HTTPException", "ErreurMetier", "PieceError", "ErreurCodee", "ValueError", "introuvable", "PlanLimitException", "TooManyRequestsException", "AppException", "ModuleInactifException"}


def _texte(n):
    if isinstance(n, ast.Constant) and isinstance(n.value, str):
        return n.value
    if isinstance(n, ast.JoinedStr):
        return "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in n.values)
    return None


def _messages_du_code():
    trouves: dict[str, str] = {}
    for dossier in ("api", "services", "core"):
        for f in sorted((RACINE / dossier).rglob("*.py")):
            for noeud in ast.walk(ast.parse(f.read_text())):
                if not isinstance(noeud, ast.Call):
                    continue
                nom = noeud.func.id if isinstance(noeud.func, ast.Name) else noeud.func.attr if isinstance(noeud.func, ast.Attribute) else ""
                if not (nom in _CLASSES or nom.endswith(("Error", "Exception"))):
                    continue
                for a in [*noeud.args[:3], *[k.value for k in noeud.keywords if k.arg in ("detail", "message", "msg")]]:
                    s = _texte(a)
                    if s and " " in s and any(c.isalpha() for c in s):
                        trouves.setdefault(s, f"{f.relative_to(RACINE)}:{noeud.lineno}")
    return trouves


# Messages d'exploitation (journaux, démarrage) ou assemblés à l'exécution : couverts par d'autres tests.
HORS_PERIMETRE = {"SECRET_KEY doit contenir au moins 32 caractères aléatoires en production.", "Limite atteinte : {} {} avec votre plan.", "{} introuvable."}


def test_tout_message_du_code_est_traduit():
    manquants = []
    for brut, endroit in _messages_du_code().items():
        if brut in HORS_PERIMETRE:
            continue
        exemple = brut.replace("{}", "X")
        if any(traduire(exemple, lang) == exemple for lang in ("en", "es", "pt")):
            manquants.append(f"{endroit} : {brut}")
    assert not manquants, "Messages sans traduction (ajoutez-les à core/messages_i18n.py) :\n" + "\n".join(manquants)


def test_messages_whatsapp_et_quotas_et_noms_traduits():
    from services.usage_service import LIBELLES
    from services.whatsapp_service import ERREURS
    for _code, _http, msg in ERREURS.values():
        assert all(traduire(msg, lang) != msg for lang in ("en", "es", "pt")), msg
    assert set(LIBELLES.values()) == set(LIBELLES_QUOTA), "LIBELLES (usage_service) et LIBELLES_QUOTA (messages_i18n) divergent"
    for libelle in LIBELLES.values():
        for lang in ("en", "es", "pt"):
            assert libelle not in traduire(f"Limite atteinte : 5 {libelle} avec votre plan.", lang) or lang == "pt" and libelle in ("clients",)
    for nom in ("Client", "Commande", "Culture", "Document", "Dépense", "Entrepôt", "Exploitation", "Fournisseur", "Lot", "Opération", "Parcelle", "Pièce", "Produit", "Récolte", "Saison", "Établissement"):
        assert all(traduire(f"{nom} introuvable.", lang) != f"{nom} introuvable." for lang in ("en", "es", "pt")), nom


# ------------------------------------------------------------------ de bout en bout
def _login_faux(client, langue):
    return client.post(f"{API}/auth/login", headers={"Accept-Language": langue}, json={"email": "personne@example.com", "mot_de_passe": "Mauvais#Mdp1"})


def test_http_langue_de_la_reponse(client, compte):
    assert _login_faux(client, "en").json()["detail"] == "Incorrect email or password."
    assert _login_faux(client, "es-ES,es;q=0.9").json()["detail"] == "Correo o contraseña incorrectos."
    assert _login_faux(client, "pt-BR").json()["detail"] == "E-mail ou senha incorretos."
    assert _login_faux(client, "fr").json()["detail"] == "E-mail ou mot de passe incorrect."
    assert client.post(f"{API}/auth/login", json={"email": "personne@example.com", "mot_de_passe": "Mauvais#Mdp1"}).json()["detail"] == "E-mail ou mot de passe incorrect."


def test_http_erreurs_metier_et_introuvable(client, compte):
    h, _ = compte
    en = {**h, "Accept-Language": "en"}
    assert client.get(f"{API}/produits/999999", headers=en).json()["detail"] == "Product not found."
    assert client.get(f"{API}/produits/999999", headers={**h, "Accept-Language": "pt"}).json()["detail"] == "Produto não encontrado."
    produit(client, h, "Sucre", stock=2, reference="REF-1")
    r = client.post(f"{API}/produits", headers=en, json={"nom": "Sucre bis", "prix_vente": 1, "reference": "REF-1"})
    assert r.status_code in (409, 422) and r.json()["detail"] == "This reference already exists."
    assert client.post(f"{API}/produits", headers={**h, "Accept-Language": "es"}, json={"nom": "Sucre ter", "prix_vente": 1, "reference": "REF-1"}).json()["detail"] == "Esta referencia ya existe."


def test_http_validation_et_mot_de_passe_faible(client):
    en = {"Accept-Language": "en"}
    r = client.post(f"{API}/auth/register", headers=en, json={"entreprise_nom": "Boutique Faible", "pays": "FR", "nom": "Test", "prenom": "Owner", "email": "faible@example.com", "mot_de_passe": "abcdefgh12"})
    assert r.status_code == 422
    j = r.json()
    assert j["code"] == "mot_de_passe_faible" and j["detail"].startswith("Password too weak: ") and "an uppercase letter" in j["detail"]
    assert "majuscule" in j["criteres"]                       # les codes restent stables, quelle que soit la langue
    r = client.post(f"{API}/auth/login", headers=en, json={"email": "pas-un-email"})
    assert r.status_code == 422 and r.json()["detail"].startswith("Invalid field “")


def test_http_plan_et_code_stable(client, compte):
    h, _ = compte
    j = client.get(f"{API}/billing", headers={**h, "Accept-Language": "es"}).json()
    assert "plans" in j                                          # une réponse normale n'est pas touchée par la traduction


def test_http_rapport_d_import_traduit(client, compte, monkeypatch):
    from services import import_service
    h, _ = compte
    vrai = import_service._nombre

    def nombre(v):
        if str(v) == "abc":
            raise ValueError("Montant invalide : abc")
        return vrai(v)
    monkeypatch.setattr(import_service, "_nombre", nombre)
    csv = "nom;prix_vente\nRiz;abc\nHuile;12\n".encode()
    envoi = lambda langue: client.post(f"{API}/imports/produits", headers={**h, "Accept-Language": langue}, files={"fichier": ("p.csv", csv)}, data={"simulation": "false"})
    r = envoi("en")
    assert r.status_code == 200, r.text
    assert r.json()["crees"] == 1 and r.json()["erreurs"] == ["Line 2: Invalid amount: abc"]
    r = client.post(f"{API}/imports/produits", headers={**h, "Accept-Language": "fr"}, files={"fichier": ("p.csv", csv.replace(b"Huile", b"Sel"))}, data={"simulation": "false"})
    assert r.json()["erreurs"] == ["Ligne 2 : Montant invalide : abc"]
