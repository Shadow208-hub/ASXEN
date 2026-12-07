"""Flutterwave (Afrique : Mobile Money MTN / Orange Money / M-Pesa, cartes, virements). Vérification serveur de chaque transaction."""
import hmac
import json
from decimal import Decimal

import httpx

from core.Config import settings
from core.pays import PAYS_AFRIQUE
from core.money import q
from .base import ErreurPasserelle, EvenementPaiement, Passerelle, SessionPaiement, SignatureInvalide

DEVISES_FLW = {"XAF", "XOF", "NGN", "GHS", "KES", "UGX", "TZS", "ZAR", "RWF", "ZMW", "EUR", "USD", "GBP"}


class Flutterwave(Passerelle):
    code, nom = "flutterwave", "Flutterwave"
    methodes = ("mobile_money", "carte", "virement")
    API = "https://api.flutterwave.com/v3"

    def configuree(self) -> bool:
        return bool(settings.FLW_SECRET_KEY and settings.FLW_SECRET_HASH)

    def disponible_pour(self, pays) -> bool:
        return (pays or "").upper() in PAYS_AFRIQUE

    def devise_debit(self, devise_entreprise: str) -> str:
        return devise_entreprise if devise_entreprise in DEVISES_FLW else "EUR"

    def _h(self) -> dict:
        return {"Authorization": f"Bearer {settings.FLW_SECRET_KEY}"}

    def creer_session(self, paiement, entreprise, email, url_succes, url_annulation, description, **_) -> SessionPaiement:
        corps = {"tx_ref": paiement.reference, "amount": str(q(paiement.montant, paiement.devise)), "currency": paiement.devise, "redirect_url": url_succes,
                 "customer": {"email": email, "name": entreprise.nom, "phonenumber": entreprise.telephone or ""},
                 "customizations": {"title": "IAPME", "description": description[:100]}, "meta": {"reference": paiement.reference}}
        try:
            r = httpx.post(f"{self.API}/payments", json=corps, headers=self._h(), timeout=20)
            r.raise_for_status()
            lien = r.json()["data"]["link"]
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            raise ErreurPasserelle("Flutterwave est injoignable ou a refusé la requête.") from exc
        return SessionPaiement(url=lien, id_externe=paiement.reference)

    def _verifier_transaction(self, id_transaction: str, reference: str) -> EvenementPaiement:
        try:
            r = httpx.get(f"{self.API}/transactions/{id_transaction}/verify", headers=self._h(), timeout=20)
            r.raise_for_status()
            data = r.json()["data"]
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            raise ErreurPasserelle("Vérification Flutterwave impossible.") from exc
        ok = data.get("status") == "successful" and data.get("tx_ref") == reference
        return EvenementPaiement(id_evenement=f"flw-{data.get('id', id_transaction)}", type="charge", reference=reference, id_externe=str(data.get("id", id_transaction)),
                                 reussi=ok if ok else (False if data.get("status") in ("failed", "cancelled") else None), pays=None,
                                 montant=Decimal(str(data["amount"])) if data.get("amount") is not None else None, devise=data.get("currency"))

    def verifier_statut(self, paiement) -> EvenementPaiement | None:
        """Réconciliation (webhook perdu) : relit la transaction par notre référence."""
        try:
            r = httpx.get(f"{self.API}/transactions/verify_by_reference", params={"tx_ref": paiement.reference}, headers=self._h(), timeout=20)
            if r.status_code == 404:
                return None
            r.raise_for_status()
            data = r.json().get("data") or {}
        except (httpx.HTTPError, ValueError) as exc:
            raise ErreurPasserelle("Vérification Flutterwave impossible.") from exc
        if not data.get("id"):
            return None
        return self._verifier_transaction(str(data["id"]), paiement.reference)

    def finaliser_retour(self, paiement, params) -> EvenementPaiement | None:
        if params.get("status") == "cancelled":
            return EvenementPaiement(id_evenement=f"flw-annule-{paiement.reference}", type="annule", reference=paiement.reference, reussi=False)
        if not params.get("transaction_id"):
            return None
        return self._verifier_transaction(params["transaction_id"], paiement.reference)

    def lire_webhook(self, en_tetes, corps) -> EvenementPaiement | None:
        secret = settings.FLW_SECRET_HASH
        if not secret or not hmac.compare_digest(en_tetes.get("verif-hash", "").encode(), secret.encode()):
            raise SignatureInvalide("Signature Flutterwave invalide.")
        evt = json.loads(corps)
        data = evt.get("data", {})
        if evt.get("event") != "charge.completed" or not data.get("id") or not data.get("tx_ref"):
            return None
        return self._verifier_transaction(str(data["id"]), data["tx_ref"])     # on ne se fie jamais au seul contenu du webhook
