"""WhatsApp Cloud API : envoi (modèle / texte), erreurs Meta, suivi des statuts, webhook signé, plafond quotidien. httpx est simulé."""
import hashlib
import hmac
import json
import uuid

import httpx
import pytest

from conftest import API, nouveau_client, produit
from core.Config import settings
from core.telephone import INDICATIFS, e164


class Rep:
    def __init__(self, data, status=200):
        self._d, self.status_code, self.text = data, status, json.dumps(data)

    def json(self):
        return self._d


@pytest.fixture()
def wa(monkeypatch):
    for k, v in {"WHATSAPP_TOKEN": "EAAG-secret", "WHATSAPP_PHONE_NUMBER_ID": "10555", "WHATSAPP_APP_SECRET": "app-secret", "WHATSAPP_VERIFY_TOKEN": "verif-123",
                 "WHATSAPP_TEMPLATE_FACTURE": None, "WHATSAPP_TEMPLATE_RELANCE": None, "WHATSAPP_MAX_PAR_JOUR": 100, "PUBLIC_URL": "https://iapme.example.com"}.items():
        monkeypatch.setattr(settings, k, v)
    appels, etat = [], {"reponse": None, "n": 0}

    def post(url, **kw):
        appels.append((url, kw))
        if etat["reponse"]:
            return etat["reponse"]
        etat["n"] += 1
        etat["dernier"] = f"wamid.{uuid.uuid4().hex}"
        return Rep({"messaging_product": "whatsapp", "contacts": [{"input": "x", "wa_id": "x"}], "messages": [{"id": etat["dernier"]}]})
    monkeypatch.setattr(httpx, "post", post)
    return appels, etat


def facture(client, h, tel="6 70 00 00 00"):
    c = nouveau_client(client, h, "Marie Client", telephone=tel)
    p = produit(client, h, "Riz", 1000, 10)
    f = client.post(f"{API}/pieces", headers=h, json={"type_piece": "facture", "client_id": c["id"], "emettre": True, "lignes": [{"produit_id": p["id"], "quantite": 2}]})
    assert f.status_code == 201, f.text
    return f.json(), c


def corps_statut(wamid, statut, erreur=None):
    st = {"id": wamid, "status": statut, "timestamp": "1700000000", "recipient_id": "237670000000"}
    if erreur:
        st["errors"] = [erreur]
    return {"object": "whatsapp_business_account", "entry": [{"id": "WABA", "changes": [{"field": "messages", "value": {"messaging_product": "whatsapp", "statuses": [st]}}]}]}


def poster_webhook(client, charge, secret="app-secret", signature=None):
    brut = json.dumps(charge).encode()
    sig = signature if signature is not None else "sha256=" + hmac.new(secret.encode(), brut, hashlib.sha256).hexdigest()
    return client.post(f"{API}/whatsapp/webhook", content=brut, headers={"X-Hub-Signature-256": sig, "Content-Type": "application/json"})


# --------------------------------------------------------------------------- numéros
def test_indicatifs_couvrent_tous_les_pays_proposes():
    from core.pays import PAYS
    assert set(PAYS) <= set(INDICATIFS)
    assert e164("6 70 00 00 00", "CM") == "237670000000"


def test_table_des_indicatifs_identique_en_javascript():
    import re
    from pathlib import Path
    js = (Path(__file__).parents[1] / "static/js/telephone.js").read_text(encoding="utf-8")
    assert dict(re.findall(r'([A-Z]{2}): "(\d+)"', js)) == INDICATIFS


def test_vecteurs_telephone():
    from pathlib import Path
    for numero, pays, attendu in json.loads((Path(__file__).parent / "vecteurs_tel.json").read_text(encoding="utf-8")):
        assert e164(numero, pays) == attendu, (numero, pays)


# --------------------------------------------------------------------------- envoi
def test_envoi_texte_libre_dans_la_fenetre(client, compte, wa):
    appels, _ = wa
    h, _d = compte
    f, c = facture(client, h)
    info = client.get(f"{API}/pieces/{f['id']}/message", headers=h).json()
    assert info["whatsapp_api"] is True and info["whatsapp_modele"] is False and info["whatsapp_numero"] == "33670000000"       # entreprise en France : un numéro local est lu comme français (saisir +237… pour l'étranger)
    r = client.post(f"{API}/pieces/{f['id']}/whatsapp", headers=h, json={"genre": "envoi", "telephone": "+237 670 00 00 00"})
    assert r.status_code == 200, r.text
    assert r.json() == {"envoye": True, "mode": "texte", "statut": "accepte", "destinataire": "237670000000"}
    url, kw = appels[0]
    assert url == "https://graph.facebook.com/v26.0/10555/messages" and kw["headers"]["Authorization"] == "Bearer EAAG-secret"
    c = kw["json"]
    assert c["messaging_product"] == "whatsapp" and c["to"] == "237670000000" and c["type"] == "text" and f["numero"] in c["text"]["body"] and "/p/" in c["text"]["body"]
    hist = client.get(f"{API}/pieces/{f['id']}/messages-whatsapp", headers=h).json()
    assert hist[0]["statut"] == "accepte" and hist[0]["mode"] == "texte"
    assert "whatsapp.envoi" in [j["action"] for j in client.get(f"{API}/entreprise/journal", headers=h).json()]


def test_envoi_par_modele_approuve_avec_variables_propres(client, compte, wa, monkeypatch):
    appels, _ = wa
    monkeypatch.setattr(settings, "WHATSAPP_TEMPLATE_FACTURE", "facture_emise")
    monkeypatch.setattr(settings, "WHATSAPP_TEMPLATE_RELANCE", "facture_relance")
    h, _d = compte
    f, c = facture(client, h, tel="+237670000000")
    assert client.get(f"{API}/pieces/{f['id']}/message", headers=h).json()["whatsapp_modele"] is True
    r = client.post(f"{API}/pieces/{f['id']}/whatsapp", headers=h, json={"genre": "envoi", "texte": "ignoré : un modèle approuvé a un texte fixe"})
    assert r.status_code == 200 and r.json()["mode"] == "modele"
    t = appels[0][1]["json"]["template"]
    assert t["name"] == "facture_emise" and t["language"] == {"code": "fr"}
    params = [p["text"] for p in t["components"][0]["parameters"]]
    assert params[0] == "Marie Client" and params[1] == f["numero"] and "2" in params[2] and params[3].startswith("https://iapme.example.com/p/")
    assert all("\n" not in p and "  " not in p for p in params)
    r = client.post(f"{API}/pieces/{f['id']}/whatsapp", headers=h, json={"genre": "relance"})
    assert r.status_code == 200 and appels[1][1]["json"]["template"]["name"] == "facture_relance"
    assert client.get(f"{API}/pieces/{f['id']}", headers=h).json()["nb_relances"] == 1


def test_numero_local_resolu_avec_le_pays_de_l_entreprise(client, wa):
    appels, _ = wa
    r = client.post(f"{API}/auth/register", json={"entreprise_nom": "Boutique CM", "pays": "CM", "nom": "T", "email": "wacm@example.com", "mot_de_passe": "Kiwi#Rapide42"})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    f, _c = facture(client, h, tel="670000001")
    assert client.get(f"{API}/pieces/{f['id']}/message", headers=h).json()["whatsapp_numero"] == "237670000001"
    assert client.post(f"{API}/pieces/{f['id']}/whatsapp", headers=h, json={}).json()["destinataire"] == "237670000001"


def test_refus_avant_appel_reseau(client, compte, wa):
    appels, _ = wa
    h, _d = compte
    f, c = facture(client, h, tel="")
    r = client.post(f"{API}/pieces/{f['id']}/whatsapp", headers=h, json={})
    assert r.status_code == 422 and r.json()["code"] == "whatsapp_numero_invalide" and r.json()["repli"] is False
    brouillon = client.post(f"{API}/pieces", headers=h, json={"type_piece": "facture", "client_id": c["id"], "lignes": [{"designation": "x", "prix_unitaire": 5, "tva_taux": 0}]}).json()
    assert client.post(f"{API}/pieces/{brouillon['id']}/whatsapp", headers=h, json={"telephone": "+237670000000"}).status_code == 422
    assert client.post(f"{API}/pieces/{f['id']}/whatsapp", headers=h, json={"genre": "autre", "telephone": "+237670000000"}).status_code == 422
    assert appels == []


def test_non_configure_propose_le_repli_lien(client, compte, monkeypatch):
    monkeypatch.setattr(settings, "WHATSAPP_TOKEN", None)
    h, _d = compte
    f, _c = facture(client, h)
    r = client.post(f"{API}/pieces/{f['id']}/whatsapp", headers=h, json={"telephone": "+237670000000"})
    assert r.status_code == 503 and r.json()["code"] == "whatsapp_non_configure" and r.json()["repli"] is True
    assert client.get(f"{API}/pieces/{f['id']}/message", headers=h).json()["whatsapp_api"] is False


@pytest.mark.parametrize("code_meta,http,interne,repli", [(131047, 422, "whatsapp_hors_fenetre", True), (131026, 422, "whatsapp_non_livrable", False), (131050, 422, "whatsapp_desinscrit", False),
                                                          (132001, 503, "whatsapp_modele", True), (190, 503, "whatsapp_config", True), (130429, 429, "whatsapp_debit", False)])
def test_erreurs_meta_traduites(client, compte, wa, code_meta, http, interne, repli):
    appels, etat = wa
    etat["reponse"] = Rep({"error": {"message": "(#%d) détail technique Meta avec jeton EAAG-secret" % code_meta, "type": "OAuthException", "code": code_meta, "fbtrace_id": "A1"}}, 400)
    h, _d = compte
    f, _c = facture(client, h)
    r = client.post(f"{API}/pieces/{f['id']}/whatsapp", headers=h, json={"telephone": "+237670000000"})
    j = r.json()
    assert r.status_code == http and j["code"] == interne and j["repli"] is repli
    assert "EAAG" not in r.text and "détail technique" not in r.text                  # ni le jeton, ni le texte brut de Meta ne sont renvoyés au client
    assert client.get(f"{API}/pieces/{f['id']}/messages-whatsapp", headers=h).json() == []      # rien n'est enregistré comme envoyé


def test_reseau_coupe_et_erreur_serveur(client, compte, wa, monkeypatch):
    appels, etat = wa
    h, _d = compte
    f, _c = facture(client, h)

    def coupe(url, **kw):
        raise httpx.ConnectTimeout("délai")
    monkeypatch.setattr(httpx, "post", coupe)
    r = client.post(f"{API}/pieces/{f['id']}/whatsapp", headers=h, json={"telephone": "+237670000000"})
    assert r.status_code == 503 and r.json()["code"] == "whatsapp_indisponible" and r.json()["repli"] is True
    monkeypatch.setattr(httpx, "post", lambda url, **kw: Rep({}, 502))
    assert client.post(f"{API}/pieces/{f['id']}/whatsapp", headers=h, json={"telephone": "+237670000000"}).status_code == 503


def test_plafond_quotidien_par_entreprise(client, compte, wa, monkeypatch):
    appels, _ = wa
    monkeypatch.setattr(settings, "WHATSAPP_MAX_PAR_JOUR", 2)
    h, _d = compte
    f, _c = facture(client, h)
    assert [client.post(f"{API}/pieces/{f['id']}/whatsapp", headers=h, json={"telephone": "+237670000000"}).status_code for _ in range(3)] == [200, 200, 429]
    assert len(appels) == 2


def test_un_autre_compte_ne_peut_pas_envoyer_ni_lire(client, compte, wa):
    appels, _ = wa
    h, _d = compte
    f, _c = facture(client, h)
    r = client.post(f"{API}/auth/register", json={"entreprise_nom": "Autre", "pays": "FR", "nom": "T", "email": "wa-autre@example.com", "mot_de_passe": "Kiwi#Rapide42"})
    h2 = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.post(f"{API}/pieces/{f['id']}/whatsapp", headers=h2, json={"telephone": "+237670000000"}).status_code == 404
    assert client.get(f"{API}/pieces/{f['id']}/messages-whatsapp", headers=h2).status_code == 404
    assert appels == []


# --------------------------------------------------------------------------- webhook
def test_verification_de_l_abonnement(client, wa):
    base = f"{API}/whatsapp/webhook"
    assert client.get(base, params={"hub.mode": "subscribe", "hub.verify_token": "verif-123", "hub.challenge": "1158201444"}).text == "1158201444"
    for p in ({"hub.mode": "subscribe", "hub.verify_token": "mauvais", "hub.challenge": "1"}, {"hub.mode": "unsubscribe", "hub.verify_token": "verif-123", "hub.challenge": "1"}, {"hub.mode": "subscribe", "hub.challenge": "1"}):
        assert client.get(base, params=p).status_code == 403
    assert client.get(base, params={"hub.mode": "subscribe", "hub.verify_token": "verif-123", "hub.challenge": "<script>"}).status_code == 400


def test_statuts_remis_et_lus_sans_retour_en_arriere(client, compte, wa):
    _, etat = wa
    h, _d = compte
    f, _c = facture(client, h)
    client.post(f"{API}/pieces/{f['id']}/whatsapp", headers=h, json={"telephone": "+237670000000"})
    wamid = etat["dernier"]
    statut = lambda: client.get(f"{API}/pieces/{f['id']}/messages-whatsapp", headers=h).json()[0]["statut"]
    assert poster_webhook(client, corps_statut(wamid, "delivered")).json() == {"mis_a_jour": 1} and statut() == "remis"
    assert poster_webhook(client, corps_statut(wamid, "sent")).json() == {"mis_a_jour": 0} and statut() == "remis"          # « sent » en retard : ignoré
    assert poster_webhook(client, corps_statut(wamid, "read")).json() == {"mis_a_jour": 1} and statut() == "lu"
    assert poster_webhook(client, corps_statut(wamid, "failed", {"code": 131026, "title": "Undeliverable"})).json() == {"mis_a_jour": 0} and statut() == "lu"
    assert poster_webhook(client, corps_statut("wamid.INCONNU", "read")).json() == {"mis_a_jour": 0}


def test_echec_de_remise_signale_avec_son_motif(client, compte, wa):
    _, etat = wa
    h, _d = compte
    f, _c = facture(client, h)
    client.post(f"{API}/pieces/{f['id']}/whatsapp", headers=h, json={"telephone": "+237670000000"})
    assert poster_webhook(client, corps_statut(etat["dernier"], "failed", {"code": 131026, "title": "Message undeliverable"})).json() == {"mis_a_jour": 1}
    m = client.get(f"{API}/pieces/{f['id']}/messages-whatsapp", headers=h).json()[0]
    assert m["statut"] == "echec" and "131026" in m["erreur"]


def test_webhook_refuse_les_appels_non_signes(client, compte, wa):
    _, etat = wa
    h, _d = compte
    f, _c = facture(client, h)
    client.post(f"{API}/pieces/{f['id']}/whatsapp", headers=h, json={"telephone": "+237670000000"})
    charge = corps_statut(etat["dernier"], "read")
    assert poster_webhook(client, charge, signature="").status_code == 400
    assert poster_webhook(client, charge, signature="sha256=" + "0" * 64).status_code == 400
    assert poster_webhook(client, charge, secret="autre-secret").status_code == 400
    assert client.post(f"{API}/whatsapp/webhook", json=charge).status_code == 400                      # pas d'en-tête du tout
    assert client.get(f"{API}/pieces/{f['id']}/messages-whatsapp", headers=h).json()[0]["statut"] == "accepte"
    assert poster_webhook(client, {"entry": "n'importe quoi"}).json() == {"mis_a_jour": 0}              # signé mais mal formé : sans effet, sans erreur 500
    brut = b"{pas du json"
    sig = "sha256=" + hmac.new(b"app-secret", brut, hashlib.sha256).hexdigest()
    assert client.post(f"{API}/whatsapp/webhook", content=brut, headers={"X-Hub-Signature-256": sig}).status_code == 400


def test_webhook_sans_secret_configure_est_ferme(client, monkeypatch):
    monkeypatch.setattr(settings, "WHATSAPP_APP_SECRET", None)
    assert client.post(f"{API}/whatsapp/webhook", json={}, headers={"X-Hub-Signature-256": "sha256=" + "0" * 64}).status_code == 503
