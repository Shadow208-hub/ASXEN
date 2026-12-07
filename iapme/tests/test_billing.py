import itertools
import json
import time
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from conftest import API, _n
from core.Config import settings
from core.security import security
from services.billing import plans
from services.billing.passerelles.base import EvenementPaiement


def inscrire(client, pays: str, **kw):
    _n[0] += 1
    r = client.post(f"{API}/auth/register", json={"entreprise_nom": f"Biz {_n[0]}", "pays": pays, "nom": "T", "email": f"b{_n[0]}@example.com", "mot_de_passe": "Kiwi#Rapide42", **kw})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def offres(client, h):
    return client.get(f"{API}/billing", headers=h).json()


def statut_paiement(client, h, ref):
    return client.get(f"{API}/billing/paiements/{ref}", headers=h).json()


# --------------------------------------------------------------------------- tarification
def test_periode_apres_fin_de_mois():
    assert plans.periode_apres(datetime(2026, 1, 31, tzinfo=timezone.utc), "mensuel") == datetime(2026, 2, 28, tzinfo=timezone.utc)
    assert plans.periode_apres(datetime(2024, 2, 29, tzinfo=timezone.utc), "annuel") == datetime(2025, 2, 28, tzinfo=timezone.utc)


def test_catalogue_ppp_et_annuel(client):
    cm = {p["code"]: p for p in offres(client, inscrire(client, "CM"))["plans"]}
    fr = {p["code"]: p for p in offres(client, inscrire(client, "FR"))["plans"]}
    assert Decimal(fr["standard"]["prix"]["mensuel"]["eur"]) == 9 and fr["standard"]["prix"]["mensuel"]["palier"] == "haut"
    assert Decimal(cm["standard"]["prix"]["mensuel"]["eur"]) == Decimal("4.50") and cm["standard"]["prix"]["mensuel"]["palier"] == "moyen_inf"
    assert Decimal(cm["standard"]["prix"]["annuel"]["eur"]) == Decimal("45.00")             # 10 mois payés
    assert cm["standard"]["prix"]["mensuel"]["devise_locale"] == "XAF" and Decimal(cm["standard"]["prix"]["mensuel"]["local"]) > 2000
    assert Decimal(cm["gratuit"]["prix"]["mensuel"]["eur"]) == 0
    assert plans.palier_pays("ZZ")[0] == "haut" and plans.palier_pays("bf")[1] >= Decimal("0.35")


def test_passerelles_par_pays(client):
    fr = {f["code"] for f in offres(client, inscrire(client, "FR"))["fournisseurs"]}
    cm = {f["code"] for f in offres(client, inscrire(client, "CM"))["fournisseurs"]}
    assert "stripe" in fr and "flutterwave" not in fr and "paypal" not in fr          # PayPal non configuré dans les tests
    assert {"stripe", "flutterwave"} <= cm and "sandbox" in cm


# --------------------------------------------------------------------------- bac à sable
def test_sandbox_active_le_plan_une_seule_fois(client):
    h = inscrire(client, "FR")
    r = client.post(f"{API}/billing/checkout", headers=h, json={"plan": "standard", "cycle": "mensuel", "fournisseur": "sandbox"})
    assert r.status_code == 201, r.text
    ref = r.json()["reference"]
    assert r.json()["montant"] == 9.0 and r.json()["devise"] == "EUR"
    assert client.get(f"{API}/billing/sandbox/{ref}").status_code == 200
    assert statut_paiement(client, h, ref)["statut"] == "en_attente" and offres(client, h)["statut"] == "essai"
    ok = client.post(f"{API}/billing/sandbox/{ref}/ok", follow_redirects=False)
    assert ok.status_code == 303 and "paiement=ok" in ok.headers["location"]
    o = offres(client, h)
    assert o["plan"] == "standard" and o["statut"] == "actif"
    fin1 = statut_paiement(client, h, ref)["periode_fin"]
    client.post(f"{API}/billing/sandbox/{ref}/ok", follow_redirects=False)              # rejeu : aucun effet
    assert statut_paiement(client, h, ref)["periode_fin"] == fin1 and len(client.get(f"{API}/billing/historique", headers=h).json()) == 1


def test_sandbox_echec_et_refus_gratuit(client):
    h = inscrire(client, "FR")
    ref = client.post(f"{API}/billing/checkout", headers=h, json={"plan": "premium", "cycle": "annuel", "fournisseur": "sandbox"}).json()["reference"]
    client.post(f"{API}/billing/sandbox/{ref}/ko", follow_redirects=False)
    assert statut_paiement(client, h, ref)["statut"] == "echoue"
    assert offres(client, h)["plan"] != "premium" or offres(client, h)["statut"] == "essai"
    client.post(f"{API}/billing/sandbox/{ref}/ok", follow_redirects=False)              # le client réessaie et paie : un succès confirmé après un échec est accepté
    assert statut_paiement(client, h, ref)["statut"] == "reussi" and offres(client, h)["statut"] == "actif"
    for corps in ({"plan": "gratuit", "cycle": "mensuel", "fournisseur": "sandbox"}, {"plan": "standard", "cycle": "hebdo", "fournisseur": "sandbox"},
                  {"plan": "standard", "cycle": "mensuel", "fournisseur": "inconnu"}, {"plan": "standard", "cycle": "mensuel", "fournisseur": "flutterwave"}):
        assert client.post(f"{API}/billing/checkout", headers=h, json=corps).status_code == 422       # flutterwave : réservé à l'Afrique


def test_checkout_reserve_au_proprietaire_et_authentifie(client, compte):
    h, _ = compte
    assert client.post(f"{API}/billing/checkout", json={"plan": "standard", "cycle": "mensuel", "fournisseur": "sandbox"}).status_code in (401, 403)
    assert client.get(f"{API}/billing/paiements/IAPME-inexistant", headers=h).status_code == 404


def test_paiement_invisible_pour_une_autre_entreprise(client):
    a, b = inscrire(client, "FR"), inscrire(client, "FR")
    ref = client.post(f"{API}/billing/checkout", headers=a, json={"plan": "standard", "cycle": "mensuel", "fournisseur": "sandbox"}).json()["reference"]
    assert client.get(f"{API}/billing/paiements/{ref}", headers=b).status_code == 404


# --------------------------------------------------------------------------- Stripe
class _Rep:
    def __init__(self, j):
        self._j = j

    def raise_for_status(self):
        pass

    def json(self):
        return self._j


def checkout_stripe(client, monkeypatch, h, plan="standard", cycle="mensuel"):
    import httpx
    vus = {}

    def faux_post(url, **kw):
        vus.update(url=url, data=kw.get("data"), headers=kw.get("headers"))
        return _Rep({"id": "cs_test_1", "url": "https://checkout.stripe.test/pay/cs_test_1"})
    monkeypatch.setattr(httpx, "post", faux_post)
    r = client.post(f"{API}/billing/checkout", headers=h, json={"plan": plan, "cycle": cycle, "fournisseur": "stripe"})
    assert r.status_code == 201, r.text
    return r.json(), vus


_evt = itertools.count(1)


def evt_stripe(ref, *, id_=None, type_="checkout.session.completed", montant=900, devise="eur", paye="paid", pays="FR"):
    id_ = id_ or f"evt_auto_{next(_evt)}"
    return json.dumps({"id": id_, "type": type_, "data": {"object": {"id": "cs_test_1", "client_reference_id": ref, "payment_status": paye, "amount_total": montant, "currency": devise,
                                                                    "customer_details": {"address": {"country": pays}}}}}).encode()


def signer(corps: bytes, t: int | None = None, secret: str | None = None) -> dict:
    t = str(int(time.time()) if t is None else t)
    return {"Stripe-Signature": f"t={t},v1={security.hmac_sha256(secret or settings.STRIPE_WEBHOOK_SECRET, f'{t}.'.encode() + corps)}", "Content-Type": "application/json"}


def test_stripe_checkout_envoie_montant_en_centimes(client, monkeypatch):
    h = inscrire(client, "CM")
    res, vus = checkout_stripe(client, monkeypatch, h, "premium", "annuel")
    assert res["url"].startswith("https://checkout.stripe.test/") and res["devise"] == "EUR" and res["montant"] == 120.0     # 24 × 0,5 × 10
    assert vus["data"]["line_items[0][price_data][unit_amount]"] == "12000" and vus["data"]["line_items[0][price_data][currency]"] == "eur"
    assert vus["headers"]["Authorization"] == "Bearer sk_test_x" and vus["data"]["client_reference_id"] == res["reference"]


def test_stripe_webhook_signature_et_idempotence(client, monkeypatch):
    h = inscrire(client, "FR")
    res, _ = checkout_stripe(client, monkeypatch, h)
    ref, corps = res["reference"], evt_stripe(res["reference"])
    url = f"{API}/billing/webhooks/stripe"
    # signatures refusées
    assert client.post(url, content=corps, headers=signer(corps, secret="mauvais")).status_code == 400
    assert client.post(url, content=corps, headers=signer(corps, t=int(time.time()) - 3600)).status_code == 400          # rejeu ancien
    assert client.post(url, content=corps + b" ", headers=signer(corps)).status_code == 400                               # corps modifié
    assert client.post(url, content=corps).status_code == 400
    assert statut_paiement(client, h, ref)["statut"] == "en_attente"
    # signature valide
    assert client.post(url, content=corps, headers=signer(corps)).status_code == 200
    assert statut_paiement(client, h, ref)["statut"] == "reussi" and offres(client, h)["plan"] == "standard"
    fin = statut_paiement(client, h, ref)["periode_fin"]
    assert client.post(url, content=corps, headers=signer(corps)).status_code == 200          # même événement rejoué
    assert statut_paiement(client, h, ref)["periode_fin"] == fin
    autre = evt_stripe(ref, id_=f"evt_2_{next(_evt)}")                                                       # autre événement pour un paiement déjà réussi
    client.post(url, content=autre, headers=signer(autre))
    assert statut_paiement(client, h, ref)["periode_fin"] == fin


def test_stripe_montant_insuffisant_ou_mauvaise_devise_refuse(client, monkeypatch):
    h = inscrire(client, "FR")
    res, _ = checkout_stripe(client, monkeypatch, h)
    corps = evt_stripe(res["reference"], montant=100)                                           # 1 € au lieu de 9 €
    client.post(f"{API}/billing/webhooks/stripe", content=corps, headers=signer(corps))
    p = statut_paiement(client, h, res["reference"])
    assert p["statut"] == "echoue" and offres(client, h)["plan"] != "standard"
    h2 = inscrire(client, "FR")
    res2, _ = checkout_stripe(client, monkeypatch, h2)
    corps2 = evt_stripe(res2["reference"], id_=f"evt_usd_{next(_evt)}", devise="usd", montant=900)
    client.post(f"{API}/billing/webhooks/stripe", content=corps2, headers=signer(corps2))
    assert statut_paiement(client, h2, res2["reference"])["statut"] == "echoue"


def test_stripe_expire_et_paiement_asynchrone(client, monkeypatch):
    h = inscrire(client, "FR")
    res, _ = checkout_stripe(client, monkeypatch, h)
    url = f"{API}/billing/webhooks/stripe"
    attente = evt_stripe(res["reference"], id_=f"evt_a_{next(_evt)}", paye="unpaid")                         # SEPA : pas encore payé
    client.post(url, content=attente, headers=signer(attente))
    assert statut_paiement(client, h, res["reference"])["statut"] == "en_attente"
    exp = evt_stripe(res["reference"], id_=f"evt_b_{next(_evt)}", type_="checkout.session.expired", paye="unpaid")
    client.post(url, content=exp, headers=signer(exp))
    assert statut_paiement(client, h, res["reference"])["statut"] == "echoue"


def test_retour_navigateur_ne_valide_jamais_un_paiement(client, monkeypatch):
    h = inscrire(client, "FR")
    res, _ = checkout_stripe(client, monkeypatch, h)
    r = client.get(f"{API}/billing/retour/stripe/{res['reference']}?status=success&payment_status=paid", follow_redirects=False)
    assert r.status_code == 303
    assert statut_paiement(client, h, res["reference"])["statut"] == "en_attente" and offres(client, h)["plan"] != "standard"


def test_garde_fou_ppp_signale_un_pays_plus_riche(client, monkeypatch):
    h = inscrire(client, "CM")                                       # palier accordé : 0,5
    res, _ = checkout_stripe(client, monkeypatch, h)
    corps = evt_stripe(res["reference"], montant=450, pays="FR")      # carte émise/facturée en France
    client.post(f"{API}/billing/webhooks/stripe", content=corps, headers=signer(corps))
    from core.database import SessionLocal
    from models.abonnement import PaiementAbonnement
    from sqlalchemy import select
    with SessionLocal() as db:
        p = db.execute(select(PaiementAbonnement).where(PaiementAbonnement.reference == res["reference"])).scalar_one()
        assert p.statut.value == "reussi" and p.alerte is True and p.pays_paiement == "FR"


def test_webhook_passerelle_inconnue_ou_non_configuree(client):
    assert client.post(f"{API}/billing/webhooks/paypal", content=b"{}").status_code == 404
    assert client.post(f"{API}/billing/webhooks/sandbox", content=b"{}").status_code == 404
    assert client.post(f"{API}/billing/webhooks/nimporte", content=b"{}").status_code == 404


# --------------------------------------------------------------------------- Flutterwave (Afrique)
def checkout_flw(client, monkeypatch, h):
    import httpx
    vus = {}

    def faux_post(url, **kw):
        vus.update(url=url, json=kw.get("json"))
        return _Rep({"status": "success", "data": {"link": "https://checkout.flutterwave.test/abc"}})
    monkeypatch.setattr(httpx, "post", faux_post)
    r = client.post(f"{API}/billing/checkout", headers=h, json={"plan": "standard", "cycle": "mensuel", "fournisseur": "flutterwave"})
    assert r.status_code == 201, r.text
    return r.json(), vus


def test_flutterwave_mobile_money_xaf_sans_decimales(client, monkeypatch):
    h = inscrire(client, "CM")
    res, vus = checkout_flw(client, monkeypatch, h)
    assert res["devise"] == "XAF" and res["montant"] == int(res["montant"]) and res["montant"] > 2000      # 4,50 € ≈ 2 950 FCFA
    assert vus["json"]["currency"] == "XAF" and vus["json"]["tx_ref"] == res["reference"] and "." not in vus["json"]["amount"]


def test_flutterwave_retour_verifie_cote_serveur(client, monkeypatch):
    from services.billing.passerelles import REGISTRE
    h = inscrire(client, "CM")
    res, _ = checkout_flw(client, monkeypatch, h)
    ref, montant = res["reference"], Decimal(str(res["montant"]))
    appels = []

    def verif(self, id_tx, reference):
        appels.append((id_tx, reference))
        return EvenementPaiement(id_evenement=f"flw-{id_tx}", type="charge", reference=reference, reussi=True, montant=montant, devise="XAF")
    monkeypatch.setattr(type(REGISTRE["flutterwave"]), "_verifier_transaction", verif)
    # sans transaction_id (ou annulé) : rien ne change / échec
    client.get(f"{API}/billing/retour/flutterwave/{ref}?status=successful", follow_redirects=False)
    assert appels == [] and statut_paiement(client, h, ref)["statut"] == "en_attente"
    r = client.get(f"{API}/billing/retour/flutterwave/{ref}?status=successful&transaction_id=998877", follow_redirects=False)
    assert appels == [("998877", ref)] and "paiement=ok" in r.headers["location"]
    assert statut_paiement(client, h, ref)["statut"] == "reussi" and offres(client, h)["plan"] == "standard"


def test_flutterwave_montant_inferieur_refuse_et_annulation(client, monkeypatch):
    from services.billing.passerelles import REGISTRE
    h = inscrire(client, "CM")
    res, _ = checkout_flw(client, monkeypatch, h)
    monkeypatch.setattr(type(REGISTRE["flutterwave"]), "_verifier_transaction",
                        lambda self, i, r: EvenementPaiement(id_evenement="flw-1", type="charge", reference=r, reussi=True, montant=Decimal("100"), devise="XAF"))
    client.get(f"{API}/billing/retour/flutterwave/{res['reference']}?transaction_id=1", follow_redirects=False)
    assert statut_paiement(client, h, res["reference"])["statut"] == "echoue" and offres(client, h)["plan"] != "standard"
    h2 = inscrire(client, "CM")
    res2, _ = checkout_flw(client, monkeypatch, h2)
    r = client.get(f"{API}/billing/retour/flutterwave/{res2['reference']}?status=cancelled", follow_redirects=False)
    assert "paiement=echec" in r.headers["location"] and statut_paiement(client, h2, res2["reference"])["statut"] == "echoue"


def test_flutterwave_webhook_exige_le_secret_hash(client, monkeypatch):
    from services.billing.passerelles import REGISTRE
    h = inscrire(client, "CM")
    res, _ = checkout_flw(client, monkeypatch, h)
    corps = json.dumps({"event": "charge.completed", "data": {"id": 4242, "tx_ref": res["reference"], "status": "successful"}}).encode()
    url = f"{API}/billing/webhooks/flutterwave"
    assert client.post(url, content=corps, headers={"verif-hash": "faux"}).status_code == 400
    assert client.post(url, content=corps).status_code == 400
    monkeypatch.setattr(type(REGISTRE["flutterwave"]), "_verifier_transaction",
                        lambda self, i, r: EvenementPaiement(id_evenement=f"flw-{i}", type="charge", reference=r, reussi=True, montant=Decimal(str(res["montant"])), devise="XAF"))
    assert client.post(url, content=corps, headers={"verif-hash": "hash-secret"}).status_code == 200
    assert statut_paiement(client, h, res["reference"])["statut"] == "reussi"
    # le contenu du webhook seul ne suffit pas : si la vérification serveur échoue, on répond 503 pour que le prestataire rejoue
    from services.billing.passerelles.base import ErreurPasserelle

    def panne(self, i, r):
        raise ErreurPasserelle("hors ligne")
    monkeypatch.setattr(type(REGISTRE["flutterwave"]), "_verifier_transaction", panne)
    autre = json.dumps({"event": "charge.completed", "data": {"id": 1, "tx_ref": "IAPME-x"}}).encode()
    assert client.post(url, content=autre, headers={"verif-hash": "hash-secret"}).status_code == 503


def test_prolongation_cumule_la_periode(client):
    h = inscrire(client, "FR")
    fins = []
    for _ in range(2):
        ref = client.post(f"{API}/billing/checkout", headers=h, json={"plan": "standard", "cycle": "mensuel", "fournisseur": "sandbox"}).json()["reference"]
        client.post(f"{API}/billing/sandbox/{ref}/ok", follow_redirects=False)
        fins.append(datetime.fromisoformat(statut_paiement(client, h, ref)["periode_fin"]))
    assert 55 <= (fins[1] - fins[0]).days + 30 <= 62 and fins[1] > fins[0]                       # le 2e mois s'ajoute à la fin du 1er, pas à « maintenant »
