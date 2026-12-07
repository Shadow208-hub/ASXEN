"""Payunit, MTN MoMo, Orange Money : création de paiement, notification signée, relecture serveur, réconciliation. Aucun appel réseau réel : httpx est simulé."""
import base64
import json
import re
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from api import billing as api_billing
from conftest import API
from core.Config import settings
from test_billing import inscrire, offres, statut_paiement


class Rep:
    def __init__(self, data=None, status=200):
        self._d, self.status_code, self.text = data if data is not None else {}, status, json.dumps(data or {})

    def json(self):
        return self._d

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("erreur", request=None, response=self)


class Faux:
    """Enregistre les appels httpx et répond via `handler(methode, url, kw)`."""

    def __init__(self, monkeypatch, handler):
        self.appels, self.handler = [], handler
        monkeypatch.setattr(httpx, "post", lambda url, **kw: self._r("post", url, kw))
        monkeypatch.setattr(httpx, "get", lambda url, **kw: self._r("get", url, kw))

    def _r(self, methode, url, kw):
        self.appels.append((methode, url, kw))
        return self.handler(methode, url, kw)

    def vers(self, fragment):
        return [(m, u, kw) for m, u, kw in self.appels if fragment in u]


@pytest.fixture()
def afrique(monkeypatch):
    for k, v in {"PUBLIC_URL": "https://iapme.example.com", "PAYUNIT_API_USER": "pu-user", "PAYUNIT_API_PASSWORD": "pu-pass", "PAYUNIT_API_KEY": "pu-key", "PAYUNIT_MODE": "test",
                 "MTN_MOMO_SUBSCRIPTION_KEY": "sub-key", "MTN_MOMO_API_USER": "mtn-user", "MTN_MOMO_API_KEY": "mtn-key", "MTN_MOMO_ENV": "sandbox", "MTN_MOMO_BASE_URL": "",
                 "OM_CLIENT_ID": "om-id", "OM_CLIENT_SECRET": "om-secret", "OM_AUTH_HEADER": None, "OM_MERCHANT_KEY": "om-merchant", "OM_COUNTRY": "dev", "OM_TOKEN_URL": "",
                 "STRIPE_ENABLED": False}.items():
        monkeypatch.setattr(settings, k, v)
    from services.billing.passerelles import mtn_momo, orange_money
    mtn_momo._jeton.oublier(); orange_money._jeton.oublier()
    api_billing._derniere_relecture.clear()


def checkout(client, h, fournisseur, **extra):
    return client.post(f"{API}/billing/checkout", headers=h, json={"plan": "standard", "cycle": "mensuel", "fournisseur": fournisseur, **extra})


def notifier(client, url_notif, corps=None, methode="post"):
    u = urlparse(url_notif)
    return getattr(client, methode)(f"{u.path}?{u.query}", **({"json": corps} if corps is not None else {}))


# --------------------------------------------------------------------------- affichage « pas encore disponible »
def test_moyens_non_disponibles_sont_listes_avec_leur_raison(client, afrique):
    fr, cm = offres(client, inscrire(client, "FR")), offres(client, inscrire(client, "CM"))
    assert {f["code"] for f in cm["fournisseurs"]} >= {"payunit", "mtn_momo", "orange_money", "flutterwave"} and "stripe" not in {f["code"] for f in cm["fournisseurs"]}
    codes_fr = {i["code"]: i for i in fr["indisponibles"]}
    assert {"stripe", "wave", "airtel_money", "mpesa", "moov_money", "cinetpay", "paystack", "virement"} <= set(codes_fr)           # Stripe (désactivé) + moyens à venir
    assert {"apple_pay", "google_pay", "sepa"} <= set(codes_fr["stripe"]["methodes"])
    assert not {"payunit", "mtn_momo", "orange_money"} & set(codes_fr)                    # passerelles camerounaises masquées hors du Cameroun
    h = inscrire(client, "CM")
    assert checkout(client, h, "wave").status_code == 422 and checkout(client, h, "stripe").status_code == 422


def test_passerelle_non_configuree_est_indisponible(client, afrique, monkeypatch):
    monkeypatch.setattr(settings, "PAYUNIT_API_KEY", None)
    cm = offres(client, inscrire(client, "CM"))
    assert "payunit" not in {f["code"] for f in cm["fournisseurs"]} and "payunit" in {i["code"] for i in cm["indisponibles"]}


# --------------------------------------------------------------------------- Payunit
def faux_payunit(monkeypatch, statut="SUCCESS", montant=None, devise="XAF"):
    etat = {"statut": statut, "montant": montant}

    def h(methode, url, kw):
        if url.endswith("/api/gateway/initialize"):
            return Rep({"status": "SUCCESS", "statusCode": 200, "message": "Transaction created!", "data": {"transaction_url": "https://gateway.payunit.net/pay/abc", "transaction_id": kw["json"]["transaction_id"]}})
        if "/api/gateway/paymentstatus/" in url:
            ref = url.rsplit("/", 1)[1]
            return Rep({"status": "SUCCESS", "statusCode": 200, "data": {"transaction_id": ref, "transaction_status": etat["statut"], "transaction_amount": etat["montant"], "transaction_currency": devise}})
        raise AssertionError(url)
    return Faux(monkeypatch, h), etat


def test_payunit_checkout_et_notification_signee(client, afrique, monkeypatch):
    faux, etat = faux_payunit(monkeypatch, statut="PENDING")
    h = inscrire(client, "CM")
    r = checkout(client, h, "payunit")
    assert r.status_code == 201, r.text
    res = r.json()
    assert res["url"] == "https://gateway.payunit.net/pay/abc" and res["devise"] == "XAF" and res["attente"] is False
    _, url, kw = faux.vers("/initialize")[0]
    assert url == "https://gateway.payunit.net/api/gateway/initialize"
    assert kw["headers"]["x-api-key"] == "pu-key" and kw["headers"]["mode"] == "test"
    assert base64.b64decode(kw["headers"]["Authorization"].split()[1]).decode() == "pu-user:pu-pass"
    c = kw["json"]
    assert c["transaction_id"] == res["reference"] and c["total_amount"] == int(res["montant"]) and c["currency"] == "XAF" and c["payment_country"] == "CM"
    assert c["return_url"].startswith("https://iapme.example.com/api/v1/billing/retour/payunit/") and re.fullmatch(r"IAPME[0-9a-f]{20}", res["reference"])
    etat["montant"] = res["montant"]
    # notification sans signature ou avec une signature falsifiée : rejetée, aucune relecture
    base = f"{API}/billing/webhooks/payunit"
    assert client.post(base, json={"transaction_id": res["reference"], "transaction_status": "SUCCESS"}).status_code == 400
    assert client.post(f"{base}?ref={res['reference']}&sig=faux", json={}).status_code == 400
    assert faux.vers("paymentstatus") == [] and statut_paiement(client, h, res["reference"])["statut"] == "en_attente"
    # la valeur « SUCCESS » envoyée dans le corps n'a aucun effet : seul compte le statut relu chez Payunit
    assert notifier(client, kw["json"]["notify_url"], {"transaction_status": "SUCCESS"}).status_code == 200
    assert offres(client, h)["statut"] == "essai"
    etat["statut"] = "SUCCESS"
    assert notifier(client, kw["json"]["notify_url"], {}).status_code == 200
    assert offres(client, h)["statut"] == "actif" and offres(client, h)["plan"] == "standard"
    fin = offres(client, h)["plan_fin"]
    assert notifier(client, kw["json"]["notify_url"], {}).status_code == 200                 # rejeu : aucune seconde activation
    assert offres(client, h)["plan_fin"] == fin


def test_payunit_exige_https_montant_et_echec(client, afrique, monkeypatch):
    faux, etat = faux_payunit(monkeypatch)
    h = inscrire(client, "CM")
    monkeypatch.setattr(settings, "PUBLIC_URL", "http://localhost:8000")
    assert checkout(client, h, "payunit").status_code == 422 and faux.vers("/initialize") == []         # Payunit n'accepte que HTTPS
    monkeypatch.setattr(settings, "PUBLIC_URL", "https://iapme.example.com")
    res = checkout(client, h, "payunit").json()
    notif = faux.vers("/initialize")[0][2]["json"]["notify_url"]
    etat.update(statut="SUCCESS", montant=1)                                                          # montant payé très inférieur au prix : refusé et signalé
    notifier(client, notif, {})
    p = statut_paiement(client, h, res["reference"])
    assert p["statut"] == "echoue" and offres(client, h)["statut"] == "essai"
    res2 = checkout(client, h, "payunit").json()
    etat["statut"] = "FAILED"
    assert notifier(client, faux.vers("/initialize")[1][2]["json"]["notify_url"], {}).status_code == 200
    assert statut_paiement(client, h, res2["reference"])["statut"] == "echoue"


def test_payunit_retour_navigateur_ne_valide_rien(client, afrique, monkeypatch):
    faux, etat = faux_payunit(monkeypatch, statut="PENDING")
    h = inscrire(client, "CM")
    res = checkout(client, h, "payunit").json()
    r = client.get(f"{API}/billing/retour/payunit/{res['reference']}?status=SUCCESS&transaction_status=SUCCESS", follow_redirects=False)
    assert "paiement=attente" in r.headers["location"] and offres(client, h)["statut"] == "essai"
    etat.update(statut="SUCCESS", montant=res["montant"])
    r = client.get(f"{API}/billing/retour/payunit/{res['reference']}", follow_redirects=False)
    assert "paiement=ok" in r.headers["location"] and offres(client, h)["statut"] == "actif" and offres(client, h)["plan"] == "standard"


# --------------------------------------------------------------------------- MTN MoMo
def faux_mtn(monkeypatch, statut="PENDING", etat_http=202):
    etat = {"statut": statut, "montant": None, "devise": "EUR", "http": etat_http}

    def h(methode, url, kw):
        if url.endswith("/collection/token/"):
            return Rep({"access_token": "jeton-mtn", "token_type": "access_token", "expires_in": 3600})
        if url.endswith("/collection/v1_0/requesttopay") and methode == "post":
            return Rep({}, etat["http"])
        if "/collection/v1_0/requesttopay/" in url:
            return Rep({"status": etat["statut"], "amount": etat["montant"], "currency": etat["devise"], "externalId": etat.get("ext"), "financialTransactionId": "123456"})
        raise AssertionError(url)
    return Faux(monkeypatch, h), etat


def test_mtn_momo_demande_poussee_puis_succes(client, afrique, monkeypatch):
    faux, etat = faux_mtn(monkeypatch)
    h = inscrire(client, "CM")
    assert checkout(client, h, "mtn_momo").status_code == 422 and faux.appels == []                    # numéro obligatoire
    assert checkout(client, h, "mtn_momo", telephone="12").status_code == 422
    r = checkout(client, h, "mtn_momo", telephone="+237 6 70 00 00 00")
    assert r.status_code == 201, r.text
    res = r.json()
    assert res["url"] is None and res["attente"] is True and res["devise"] == "EUR"                     # bac à sable MTN : euro uniquement
    assert len(faux.vers("/collection/token/")) == 1
    _, url, kw = faux.vers("/requesttopay")[0]
    assert url == "https://sandbox.momodeveloper.mtn.com/collection/v1_0/requesttopay"
    e = kw["headers"]
    assert e["Authorization"] == "Bearer jeton-mtn" and e["Ocp-Apim-Subscription-Key"] == "sub-key" and e["X-Target-Environment"] == "sandbox"
    assert e["X-Reference-Id"] == str(uuid.uuid5(uuid.NAMESPACE_URL, f"iapme-mtn|{res['reference']}")) and e["X-Callback-Url"].startswith("https://iapme.example.com/api/v1/billing/webhooks/mtn_momo?ref=")
    assert kw["json"]["payer"] == {"partyIdType": "MSISDN", "partyId": "237670000000"} and kw["json"]["externalId"] == res["reference"] and kw["json"]["currency"] == "EUR"
    base64.b64decode(faux.vers("/collection/token/")[0][2]["headers"]["Authorization"].split()[1])
    # le client n'a pas encore validé : le serveur relit l'état chez MTN (au plus toutes les 4 s) et reste en attente
    etat["ext"] = res["reference"]
    p = statut_paiement(client, h, res["reference"])
    assert p["statut"] == "en_attente" and p["attente"] is True
    # validation avec le code PIN : la notification MTN (non signée) déclenche la relecture
    etat.update(statut="SUCCESSFUL", montant=str(res["montant"]))
    assert notifier(client, e["X-Callback-Url"], {"status": "SUCCESSFUL"}, methode="put").status_code == 200
    assert statut_paiement(client, h, res["reference"])["statut"] == "reussi" and offres(client, h)["statut"] == "actif" and offres(client, h)["plan"] == "standard"
    assert len(faux.vers("/collection/token/")) == 1                                                    # jeton réutilisé


def test_mtn_momo_echec_et_relecture_par_sondage(client, afrique, monkeypatch):
    faux, etat = faux_mtn(monkeypatch)
    h = inscrire(client, "CM")
    res = checkout(client, h, "mtn_momo", telephone="670000000").json()
    etat.update(statut="FAILED", ext=res["reference"])
    assert statut_paiement(client, h, res["reference"])["statut"] == "echoue" and offres(client, h)["statut"] == "essai"
    # refus de MTN à la création : erreur claire, aucun paiement fantôme à payer
    etat["http"] = 400
    r = checkout(client, h, "mtn_momo", telephone="670000000")
    assert r.status_code == 422 and "MTN" in r.json()["detail"]


def test_mtn_momo_production_en_fcfa_sans_decimales(client, afrique, monkeypatch):
    for k, v in {"MTN_MOMO_ENV": "mtncameroon", "MTN_MOMO_CURRENCY": "XAF"}.items():
        monkeypatch.setattr(settings, k, v)
    faux, _ = faux_mtn(monkeypatch)
    res = checkout(client, inscrire(client, "CM"), "mtn_momo", telephone="237670000000").json()
    _, url, kw = faux.vers("/requesttopay")[0]
    assert url.startswith("https://proxy.momoapi.mtn.com/") and kw["headers"]["X-Target-Environment"] == "mtncameroon"
    assert res["devise"] == "XAF" and kw["json"]["currency"] == "XAF" and kw["json"]["amount"] == str(int(res["montant"]))


# --------------------------------------------------------------------------- Orange Money
def faux_orange(monkeypatch, statut="INITIATED", token_v3=200):
    etat = {"statut": statut}

    def h(methode, url, kw):
        if url.endswith("/oauth/v3/token"):
            return Rep({"token_type": "Bearer", "access_token": "jeton-om", "expires_in": 3600}, token_v3)
        if url.endswith("/oauth/v2/token"):
            return Rep({"token_type": "Bearer", "access_token": "jeton-om-v2", "expires_in": 3600})
        if url.endswith("/v1/webpayment"):
            return Rep({"status": 201, "message": "OK", "pay_token": "PT123", "payment_url": "https://webpayment-sb.orange-money.com/payment/pay_token/PT123", "notif_token": "NT456"})
        if url.endswith("/v1/transactionstatus"):
            return Rep({"status": etat["statut"], "order_id": kw["json"]["order_id"], "txnid": "MP2026"})
        raise AssertionError(url)
    return Faux(monkeypatch, h), etat


def test_orange_money_webpayment_et_notification(client, afrique, monkeypatch):
    faux, etat = faux_orange(monkeypatch)
    h = inscrire(client, "CM")
    res = checkout(client, h, "orange_money").json()
    assert res["url"] == "https://webpayment-sb.orange-money.com/payment/pay_token/PT123" and res["devise"] == "XAF"
    _, url, kw = faux.vers("/v1/webpayment")[0]
    assert url == "https://api.orange.com/orange-money-webpay/dev/v1/webpayment" and kw["headers"]["Authorization"] == "Bearer jeton-om"
    c = kw["json"]
    assert c["merchant_key"] == "om-merchant" and c["currency"] == "OUV" and c["order_id"] == res["reference"] and c["amount"] == int(res["montant"]) and c["lang"] == "fr"
    assert c["return_url"].endswith(f"/billing/retour/orange_money/{res['reference']}") and "sig=" in c["notif_url"] and c["cancel_url"].endswith("/?paiement=annule")
    assert base64.b64decode(faux.vers("/oauth/v3/token")[0][2]["headers"]["Authorization"].split()[1]).decode() == "om-id:om-secret"
    # notification : « SUCCESS » dans le corps ne suffit pas — Orange est interrogé avec order_id, amount et pay_token
    assert notifier(client, c["notif_url"], {"status": "SUCCESS", "notif_token": "NT456", "txnid": "x"}).status_code == 200
    assert offres(client, h)["statut"] == "essai"
    _, _, kws = faux.vers("/transactionstatus")[0]
    assert kws["json"] == {"order_id": res["reference"], "amount": c["amount"], "pay_token": "PT123"}
    etat["statut"] = "SUCCESS"
    assert notifier(client, c["notif_url"], {}).status_code == 200
    assert offres(client, h)["statut"] == "actif" and offres(client, h)["plan"] == "standard" and statut_paiement(client, h, res["reference"])["statut"] == "reussi"


def test_orange_money_expire_et_repli_sur_oauth_v2(client, afrique, monkeypatch):
    faux, etat = faux_orange(monkeypatch, token_v3=404)
    h = inscrire(client, "CM")
    res = checkout(client, h, "orange_money").json()
    assert faux.vers("/oauth/v2/token") and faux.vers("/v1/webpayment")[0][2]["headers"]["Authorization"] == "Bearer jeton-om-v2"
    etat["statut"] = "EXPIRED"
    client.get(f"{API}/billing/retour/orange_money/{res['reference']}", follow_redirects=False)
    assert statut_paiement(client, h, res["reference"])["statut"] == "echoue"


def test_orange_money_production_cameroun_en_xaf(client, afrique, monkeypatch):
    monkeypatch.setattr(settings, "OM_COUNTRY", "cm")
    faux, _ = faux_orange(monkeypatch)
    checkout(client, inscrire(client, "CM"), "orange_money")
    _, url, kw = faux.vers("/v1/webpayment")[0]
    assert url == "https://api.orange.com/orange-money-webpay/cm/v1/webpayment" and kw["json"]["currency"] == "XAF"


# --------------------------------------------------------------------------- réconciliation
def test_reconciliation_des_paiements_restes_en_attente(client, afrique, monkeypatch):
    from core.database import SessionLocal
    from models.abonnement import PaiementAbonnement
    from services.billing.facturation_service import FacturationService
    faux, etat = faux_payunit(monkeypatch, statut="PENDING")
    h = inscrire(client, "CM")
    ancien, recent = checkout(client, h, "payunit").json(), checkout(client, h, "payunit").json()
    with SessionLocal() as db:
        for ref, age in ((ancien["reference"], timedelta(hours=30)), (recent["reference"], timedelta(seconds=5))):
            p = db.query(PaiementAbonnement).filter_by(reference=ref).one()
            p.created_at = datetime.now(timezone.utc) - age
        db.commit()
        assert FacturationService.reconcilier(db) == 1                                    # le paiement de 5 s est laissé tranquille
    assert statut_paiement(client, h, ancien["reference"])["statut"] == "echoue"           # 30 h sans résultat : clos
    assert statut_paiement(client, h, recent["reference"])["statut"] == "en_attente"
    etat.update(statut="SUCCESS", montant=recent["montant"])                                # notification perdue : la relecture périodique rattrape le paiement
    with SessionLocal() as db:
        p = db.query(PaiementAbonnement).filter_by(reference=recent["reference"]).one()
        p.created_at = datetime.now(timezone.utc) - timedelta(minutes=10)
        db.commit()
        FacturationService.reconcilier(db)
    assert offres(client, h)["statut"] == "actif" and offres(client, h)["plan"] == "standard"


# --------------------------------------------------------------------------- application mobile : retour par lien profond
def test_retour_de_paiement_pour_l_application_mobile(client, afrique, monkeypatch):
    faux, etat = faux_payunit(monkeypatch, statut="PENDING")
    h = inscrire(client, "CM")
    res = checkout(client, h, "payunit", app=True).json()
    c = faux.vers("/initialize")[0][2]["json"]
    assert c["return_url"] == f"https://iapme.example.com/api/v1/billing/retour-app/payunit/{res['reference']}" and "?" not in c["return_url"]
    r = client.get(f"{API}/billing/retour-app/payunit/{res['reference']}?status=SUCCESS", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == f"/static/retour-app.html?etat=attente&ref={res['reference']}" and offres(client, h)["statut"] == "essai"
    etat.update(statut="SUCCESS", montant=res["montant"])
    r = client.get(f"{API}/billing/retour-app/payunit/{res['reference']}", follow_redirects=False)
    assert r.headers["location"] == f"/static/retour-app.html?etat=ok&ref={res['reference']}" and offres(client, h)["plan"] == "standard"
    page = client.get("/static/retour-app.html")
    assert page.status_code == 200 and "iapme://paiement" in page.text
    assert client.get("/static/js/retour-app.js").status_code == 200
    # sans l'indication « app », le comportement web est inchangé
    res2 = checkout(client, h, "payunit").json()
    assert "/billing/retour/payunit/" in faux.vers("/initialize")[1][2]["json"]["return_url"] and res2["reference"] != res["reference"]
