"""Politique de mot de passe, verrouillage, sessions révocables, double authentification, cloisonnement des rôles."""
import json
from pathlib import Path

import pytest

from conftest import API
from core import totp
from core.mot_de_passe import criteres_manquants
from core.ratelimit import reinitialiser

MDP = "Kiwi#Rapide42"
VECTEURS = json.loads((Path(__file__).parent / "vecteurs_mdp.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("v", VECTEURS, ids=[v["mdp"] or "(vide)" for v in VECTEURS])
def test_vecteurs_politique(v):
    assert criteres_manquants(v["mdp"], email=v["email"], noms=v["noms"]) == v["manque"]


def test_inscription_refuse_les_mots_de_passe_hors_politique(client):
    base = {"entreprise_nom": "Faible SARL", "nom": "Brando", "email": "politique@example.com"}
    for mdp, critere in (("Ab#1xyz", "longueur_min"), ("Ab#1xyzQw2Lm9Pk7Zz", "longueur_max"), ("abcdefg#1k", "majuscule"), ("Solide2026ab", "symbole"), ("Password1!", "courant"), ("Brando#Lune84", "personnel")):
        r = client.post(f"{API}/auth/register", json={**base, "mot_de_passe": mdp})
        assert r.status_code == 422, (mdp, r.text)
        j = r.json()
        assert j["code"] == "mot_de_passe_faible" and critere in j["criteres"], (mdp, j)
    assert client.post(f"{API}/auth/register", json={**base, "mot_de_passe": "Zx9$kLm2Qw8!rT4y"}).status_code == 201     # exactement 16 caractères


def test_changement_de_mot_de_passe_ferme_les_autres_sessions(client, compte):
    h, d = compte
    email = d["utilisateur"]["email"]
    autre = client.post(f"{API}/auth/login", json={"email": email, "mot_de_passe": MDP}).json()["access_token"]
    ha = {"Authorization": f"Bearer {autre}"}
    assert client.get(f"{API}/auth/me", headers=ha).status_code == 200
    assert client.post(f"{API}/auth/changer-mot-de-passe", headers=h, json={"ancien": MDP, "nouveau": "faible"}).status_code == 422
    assert client.post(f"{API}/auth/changer-mot-de-passe", headers=h, json={"ancien": MDP, "nouveau": MDP}).status_code == 422          # identique
    assert client.post(f"{API}/auth/changer-mot-de-passe", headers=h, json={"ancien": "mauvais", "nouveau": "Vert#Lagon2027"}).status_code == 400
    r = client.post(f"{API}/auth/changer-mot-de-passe", headers=h, json={"ancien": MDP, "nouveau": "Vert#Lagon2027"})
    assert r.status_code == 200
    neuf = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get(f"{API}/auth/me", headers=h).status_code == 401           # ancien jeton de cet appareil
    assert client.get(f"{API}/auth/me", headers=ha).status_code == 401          # autre appareil déconnecté
    assert client.get(f"{API}/auth/me", headers=neuf).status_code == 200        # le jeton renvoyé garde la session courante
    assert client.post(f"{API}/auth/login", json={"email": email, "mot_de_passe": "Vert#Lagon2027"}).status_code == 200


def test_deconnexion_globale(client, compte):
    h, d = compte
    r = client.post(f"{API}/auth/deconnexion-globale", headers=h)
    assert r.status_code == 200
    assert client.get(f"{API}/auth/me", headers=h).status_code == 401
    assert client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"}).status_code == 200


def test_verrouillage_apres_echecs_puis_deblocage_par_reinitialisation(client, compte):
    _, d = compte
    email = d["utilisateur"]["email"]
    reinitialiser()
    for _ in range(5):
        assert client.post(f"{API}/auth/login", json={"email": email, "mot_de_passe": "Mauvais#Mdp1"}).status_code == 401
    r = client.post(f"{API}/auth/login", json={"email": email, "mot_de_passe": MDP})       # même avec le bon mot de passe : compte verrouillé
    assert r.status_code == 429 and r.json()["code"] == "trop_de_tentatives"
    inconnu = [client.post(f"{API}/auth/login", json={"email": "fantome@example.com", "mot_de_passe": "Mauvais#Mdp1"}).status_code for _ in range(6)]
    assert inconnu[:5] == [401] * 5 and inconnu[5] == 429             # même comportement pour un e-mail inexistant : pas d'énumération de comptes
    lien = client.post(f"{API}/auth/mot-de-passe-oublie", json={"email": email}).json()["lien_dev"]
    jeton = lien.split("reset=")[1]
    assert client.post(f"{API}/auth/reinitialiser", json={"jeton": jeton, "mot_de_passe": "Orange#Soleil9"}).status_code == 200
    assert client.post(f"{API}/auth/login", json={"email": email, "mot_de_passe": "Orange#Soleil9"}).status_code == 200
    reinitialiser()


def test_journal_des_connexions(client, compte):
    h, d = compte
    reinitialiser()
    client.post(f"{API}/auth/login", json={"email": d["utilisateur"]["email"], "mot_de_passe": "Faux#Mdp123"})
    client.post(f"{API}/auth/login", json={"email": d["utilisateur"]["email"], "mot_de_passe": MDP})
    actions = [j["action"] for j in client.get(f"{API}/entreprise/journal", headers=h).json()]
    assert "auth.echec" in actions and "auth.connexion" in actions
    reinitialiser()


def test_totp_vecteur_rfc6238():
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"          # « 12345678901234567890 » : secret de test de la RFC 6238
    assert totp.code_pour(secret, 59 // 30) == "287082"         # T = 59 s → 94287082 en 8 chiffres, donc 287082 en 6 chiffres
    assert totp.verifier(secret, "287082", maintenant=59) == 1
    assert totp.verifier(secret, "287082", dernier_pas=1, maintenant=59) is None      # rejeu refusé
    assert totp.verifier(secret, "287083", maintenant=59) is None


def _code_actuel(secret):
    return totp.code_pour(secret, totp.pas_courant())


def test_double_authentification_complete(client, compte):
    h, d = compte
    email = d["utilisateur"]["email"]
    reinitialiser()
    prep = client.post(f"{API}/auth/2fa/preparer", headers=h).json()
    assert prep["uri"].startswith("otpauth://totp/IAPME") and len(prep["secret"]) == 32
    assert client.post(f"{API}/auth/2fa/activer", headers=h, json={"code": "000000"}).status_code == 422
    act = client.post(f"{API}/auth/2fa/activer", headers=h, json={"code": _code_actuel(prep["secret"])})
    assert act.status_code == 200 and len(act.json()["codes_secours"]) == 8
    secours = act.json()["codes_secours"]
    assert client.get(f"{API}/auth/securite", headers=h).json() == {**client.get(f"{API}/auth/securite", headers=h).json(), "totp_actif": True, "codes_secours_restants": 8}
    # le secret n'est jamais stocké en clair
    from core.database import SessionLocal
    from models.utilisateur import Utilisateur
    with SessionLocal() as db:
        u = db.get(Utilisateur, d["utilisateur"]["id"])
        assert prep["secret"] not in (u.totp_secret or "") and prep["secret"] not in (u.codes_secours or "")
    # connexion : le mot de passe seul ne suffit plus
    r = client.post(f"{API}/auth/login", json={"email": email, "mot_de_passe": MDP})
    assert r.status_code == 401 and r.json()["code"] == "2fa_requis"
    r = client.post(f"{API}/auth/login", json={"email": email, "mot_de_passe": MDP, "code": "123456"})
    assert r.status_code == 401 and r.json()["code"] == "2fa_invalide"
    # le code qui a servi à activer ne peut pas être rejoué ; on attend le pas suivant en forçant le suivant (fenêtre ±1)
    suivant = totp.code_pour(prep["secret"], totp.pas_courant() + 1)
    assert client.post(f"{API}/auth/login", json={"email": email, "mot_de_passe": MDP, "code": suivant}).status_code == 200
    assert client.post(f"{API}/auth/login", json={"email": email, "mot_de_passe": MDP, "code": suivant}).status_code == 401      # rejeu refusé
    # code de secours : valable une seule fois
    assert client.post(f"{API}/auth/login", json={"email": email, "mot_de_passe": MDP, "code": secours[0]}).status_code == 200
    assert client.post(f"{API}/auth/login", json={"email": email, "mot_de_passe": MDP, "code": secours[0]}).status_code == 401
    assert client.get(f"{API}/auth/securite", headers=h).json()["codes_secours_restants"] == 7
    # désactivation : mot de passe ET code
    assert client.post(f"{API}/auth/2fa/desactiver", headers=h, json={"mot_de_passe": "Faux#Mdp123", "code": secours[1]}).status_code == 400
    assert client.post(f"{API}/auth/2fa/desactiver", headers=h, json={"mot_de_passe": MDP, "code": secours[1]}).status_code == 200
    assert client.post(f"{API}/auth/login", json={"email": email, "mot_de_passe": MDP}).status_code == 200
    reinitialiser()


def _membre(client, h, role, n):
    email = f"membre{role}{n}@example.com"
    r = client.post(f"{API}/entreprise/equipe", headers=h, json={"nom": "Dupont", "email": email, "role": role, "mot_de_passe": MDP})
    assert r.status_code == 201, r.text
    login = client.post(f"{API}/auth/login", json={"email": email, "mot_de_passe": MDP}).json()
    return r.json(), {"Authorization": f"Bearer {login['access_token']}"}


def test_un_administrateur_ne_prend_pas_le_compte_du_proprietaire(client, compte):
    h, d = compte
    admin, ha = _membre(client, h, "admin", 1)
    proprio_id = d["utilisateur"]["id"]
    assert client.patch(f"{API}/entreprise/equipe/{proprio_id}", headers=ha, json={"mot_de_passe": "Pirate#Prise77"}).status_code == 403
    assert client.post(f"{API}/entreprise/equipe/{proprio_id}/reinitialiser-2fa", headers=ha).status_code == 403
    assert client.post(f"{API}/auth/login", json={"email": d["utilisateur"]["email"], "mot_de_passe": "Pirate#Prise77"}).status_code == 401
    # le propriétaire, lui, peut réinitialiser un admin et la 2FA d'un manager ; le changement de mot de passe ferme la session du membre
    manager, hm = _membre(client, h, "manager", 1)
    assert client.patch(f"{API}/entreprise/equipe/{manager['id']}", headers=h, json={"mot_de_passe": "Neuf#Manager55"}).status_code == 200
    assert client.get(f"{API}/auth/me", headers=hm).status_code == 401
    assert client.patch(f"{API}/entreprise/equipe/{manager['id']}", headers=h, json={"mot_de_passe": "faible"}).status_code == 422
    assert client.post(f"{API}/entreprise/equipe/{manager['id']}/reinitialiser-2fa", headers=h).status_code == 200


def test_x_forwarded_for_ignore_sans_proxy_de_confiance(client, compte):
    """Sans TRUSTED_PROXIES, un en-tête X-Forwarded-For falsifié ne contourne pas la limite par adresse."""
    from starlette.requests import Request
    from core.ratelimit import ip_client
    scope = {"type": "http", "headers": [(b"x-forwarded-for", b"1.2.3.4")], "client": ("9.9.9.9", 1234)}
    assert ip_client(Request(scope)) == "9.9.9.9"


# --------------------------------------------------------------------------- suppression de compte (boutiques d'applications, droit à l'effacement)
def test_suppression_du_compte_membre(client, compte):
    h, d = compte
    membre, hm = _membre(client, h, "manager", 7)
    sup = f"{API}/auth/compte/supprimer"
    assert client.post(sup, headers=hm, json={"mot_de_passe": MDP}).status_code == 422                                  # case de confirmation obligatoire
    assert client.post(sup, headers=hm, json={"mot_de_passe": "Faux#Mdp123", "confirmer": True}).status_code == 400
    assert client.post(sup, headers=hm, json={"mot_de_passe": MDP, "confirmer": True}).json() == {"supprime": True, "entreprise_supprimee": False}
    assert client.get(f"{API}/auth/me", headers=hm).status_code == 401
    assert client.post(f"{API}/auth/login", json={"email": membre["email"], "mot_de_passe": MDP}).status_code == 401
    assert client.get(f"{API}/auth/me", headers=h).status_code == 200                                                    # l'entreprise et son propriétaire sont intacts
    assert membre["id"] not in [m["id"] for m in client.get(f"{API}/entreprise/equipe", headers=h).json()]


def test_suppression_du_proprietaire_efface_toute_l_entreprise_et_rien_d_autre(client, compte):
    from conftest import nouveau_client, produit
    from core.database import SessionLocal
    from models.clients import Client
    from models.entreprise import Entreprise
    from models.produit import Produit
    from models.utilisateur import Utilisateur
    h, d = compte
    ent_id = d["entreprise"]["id"]
    nouveau_client(client, h, "Client à effacer")
    produit(client, h, "Riz à effacer")
    _membre(client, h, "employee", 8)
    h2, d2 = (lambda r: ({"Authorization": f"Bearer {r['access_token']}"}, r))(client.post(f"{API}/auth/register", json={"entreprise_nom": "Autre SARL", "pays": "FR", "nom": "Autre", "email": "autre-sup@example.com", "mot_de_passe": MDP}).json())
    nouveau_client(client, h2, "Client à garder")
    assert client.post(f"{API}/auth/compte/supprimer", headers=h, json={"mot_de_passe": MDP, "confirmer": True}).json() == {"supprime": True, "entreprise_supprimee": True}
    with SessionLocal() as db:
        assert db.get(Entreprise, ent_id) is None
        assert db.query(Utilisateur).filter_by(entreprise_id=ent_id).count() == 0 and db.query(Client).filter_by(entreprise_id=ent_id).count() == 0 and db.query(Produit).filter_by(entreprise_id=ent_id).count() == 0
        assert db.query(Client).filter_by(entreprise_id=d2["entreprise"]["id"]).count() == 1                           # l'autre entreprise n'est pas touchée
    assert client.get(f"{API}/auth/me", headers=h).status_code == 401
    assert client.get(f"{API}/clients", headers=h2).status_code == 200


def test_suppression_exige_le_second_facteur(client, compte):
    h, d = compte
    reinitialiser()
    prep = client.post(f"{API}/auth/2fa/preparer", headers=h).json()
    client.post(f"{API}/auth/2fa/activer", headers=h, json={"code": _code_actuel(prep["secret"])})
    sup = f"{API}/auth/compte/supprimer"
    r = client.post(sup, headers=h, json={"mot_de_passe": MDP, "confirmer": True})
    assert r.status_code == 401 and r.json()["code"] == "2fa_requis"
    assert client.post(sup, headers=h, json={"mot_de_passe": MDP, "confirmer": True, "code": "000000"}).json()["code"] == "2fa_invalide"
    assert client.get(f"{API}/auth/me", headers=h).status_code == 200
    suivant = totp.code_pour(prep["secret"], totp.pas_courant() + 1)
    assert client.post(sup, headers=h, json={"mot_de_passe": MDP, "confirmer": True, "code": suivant}).status_code == 200
    reinitialiser()
