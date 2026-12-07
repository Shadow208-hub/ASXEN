"""Orange Money — Web Payment (Cameroun et autres pays Orange) : le client est redirigé vers la page de paiement Orange.

Flux : jeton OAuth (Basic) → POST /orange-money-webpay/{pays}/v1/webpayment → `payment_url` ; la notification `notif_url` n'est pas signée,
on relit donc l'état par POST /orange-money-webpay/{pays}/v1/transactionstatus {order_id, amount, pay_token} (SUCCESS / FAILED / EXPIRED / PENDING / INITIATED).
Bac à sable : segment « dev » et devise « OUV ». La documentation officielle est réservée aux marchands inscrits : les chemins ci-dessous suivent les SDK
publics et sont modifiables (OM_API_BASE, OM_TOKEN_URL, OM_COUNTRY) sans toucher au code.
"""
import base64
from decimal import Decimal

from core.Config import settings
from core.money import q
from .base import ErreurPasserelle, EvenementPaiement, Passerelle, SessionPaiement
from .outils import CacheJeton, appeler, json_de

_jeton = CacheJeton()


class OrangeMoney(Passerelle):
    code, nom = "orange_money", "Orange Money"
    methodes = ("mobile_money",)
    verification_par_notification = True

    def configuree(self) -> bool:
        return bool((settings.OM_AUTH_HEADER or (settings.OM_CLIENT_ID and settings.OM_CLIENT_SECRET)) and settings.OM_MERCHANT_KEY)

    def disponible_pour(self, pays) -> bool:
        return (pays or "").upper() in settings.om_pays

    def devise_debit(self, devise_entreprise: str) -> str:
        return "XAF"                                   # montant exprimé en FCFA ; en bac à sable la devise envoyée à Orange est « OUV » (voir _devise_api)

    @staticmethod
    def _devise_api() -> str:
        return (settings.OM_CURRENCY or ("OUV" if settings.OM_COUNTRY.lower() == "dev" else "XAF")).upper()

    @staticmethod
    def _basic() -> str:
        if settings.OM_AUTH_HEADER:
            v = settings.OM_AUTH_HEADER.strip()
            return v if v.lower().startswith("basic ") else f"Basic {v}"
        return "Basic " + base64.b64encode(f"{settings.OM_CLIENT_ID}:{settings.OM_CLIENT_SECRET}".encode()).decode()

    def _url(self, chemin: str) -> str:
        return f"{settings.OM_API_BASE.rstrip('/')}/orange-money-webpay/{settings.OM_COUNTRY.lower()}/v1/{chemin}"

    def _token(self) -> str:
        def obtenir():
            urls = [settings.OM_TOKEN_URL] if settings.OM_TOKEN_URL else [f"{settings.OM_API_BASE.rstrip('/')}/oauth/v3/token", f"{settings.OM_API_BASE.rstrip('/')}/oauth/v2/token"]
            for url in urls:
                r = appeler("Orange Money", "post", url, data={"grant_type": "client_credentials"}, headers={"Authorization": self._basic(), "Accept": "application/json"})
                if r.status_code in (404, 410):
                    continue                              # version d'API retirée : on essaie la suivante
                j = json_de("Orange Money", r)
                if r.status_code >= 400 or not j.get("access_token"):
                    raise ErreurPasserelle("Orange Money a refusé l'authentification (vérifiez les identifiants du portail Orange).")
                return j["access_token"], j.get("expires_in", 3600)
            raise ErreurPasserelle("Orange Money : adresse d'authentification introuvable (variable OM_TOKEN_URL).")
        return _jeton.obtenir(obtenir)

    def _h(self) -> dict:
        return {"Authorization": f"Bearer {self._token()}", "Accept": "application/json", "Content-Type": "application/json"}

    def creer_session(self, paiement, entreprise, email, url_succes, url_annulation, description, *, telephone=None, url_notification=None) -> SessionPaiement:
        corps = {"merchant_key": settings.OM_MERCHANT_KEY, "currency": self._devise_api(), "order_id": paiement.reference, "amount": int(q(paiement.montant, paiement.devise)),
                 "return_url": url_succes, "cancel_url": url_annulation, "notif_url": url_notification or "", "lang": "en" if entreprise.langue == "en" else "fr", "reference": "IAPME"}
        r = appeler("Orange Money", "post", self._url("webpayment"), json=corps, headers=self._h())
        j = json_de("Orange Money", r)
        lien = j.get("payment_url")
        if r.status_code >= 400 or not lien or not j.get("pay_token") or not str(lien).startswith("https://"):
            raise ErreurPasserelle(f"Orange Money a refusé la demande de paiement{(' : ' + str(j['message'])[:120]) if j.get('message') else ''}.")
        return SessionPaiement(url=str(lien), id_externe=str(j["pay_token"]))

    def verifier_statut(self, paiement) -> EvenementPaiement | None:
        if not paiement.transaction_externe_id:
            return None
        corps = {"order_id": paiement.reference, "amount": int(q(paiement.montant, paiement.devise)), "pay_token": paiement.transaction_externe_id}
        r = appeler("Orange Money", "post", self._url("transactionstatus"), json=corps, headers=self._h())
        if r.status_code in (400, 404):
            return None
        if r.status_code >= 400:
            raise ErreurPasserelle("Orange Money a refusé la vérification du paiement.")
        j = json_de("Orange Money", r)
        if j.get("order_id") and str(j["order_id"]) != paiement.reference:
            raise ErreurPasserelle("Orange Money a répondu pour une autre transaction.")
        statut = str(j.get("status") or "").upper()
        if statut == "SUCCESS":      # la requête portait déjà le montant attendu : Orange ne répond SUCCESS que pour cette commande et ce montant
            return EvenementPaiement(id_evenement=f"om-{paiement.reference}-ok", type="transactionstatus", reference=paiement.reference, id_externe=str(j.get("txnid") or paiement.transaction_externe_id),
                                     reussi=True, montant=Decimal(q(paiement.montant, paiement.devise)), devise=paiement.devise)
        if statut in ("FAILED", "EXPIRED"):
            return EvenementPaiement(id_evenement=f"om-{paiement.reference}-{statut.lower()}", type="transactionstatus", reference=paiement.reference, id_externe=paiement.transaction_externe_id, reussi=False)
        return None

    def finaliser_retour(self, paiement, params) -> EvenementPaiement | None:
        return self.verifier_statut(paiement)
