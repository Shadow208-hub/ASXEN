"""PayPal Orders v2 : création → approbation par le client → capture serveur au retour ; webhooks vérifiés auprès de PayPal."""
import json
from decimal import Decimal

import httpx

from core.Config import settings
from core.money import q
from .base import ErreurPasserelle, EvenementPaiement, Passerelle, SessionPaiement, SignatureInvalide

DEVISES_PAYPAL = {"EUR", "USD", "GBP", "CAD", "AUD", "CHF", "JPY", "SEK", "NOK", "DKK", "PLN", "CZK", "HUF", "MXN", "BRL", "SGD", "HKD", "NZD", "ILS", "PHP", "THB", "TWD"}


class PayPal(Passerelle):
    code, nom = "paypal", "PayPal"
    methodes = ("paypal", "carte")

    @property
    def base(self) -> str:
        return "https://api-m.paypal.com" if settings.PAYPAL_ENV == "live" else "https://api-m.sandbox.paypal.com"

    def configuree(self) -> bool:
        return bool(settings.PAYPAL_CLIENT_ID and settings.PAYPAL_CLIENT_SECRET)

    def _jeton(self) -> str:
        try:
            r = httpx.post(f"{self.base}/v1/oauth2/token", data={"grant_type": "client_credentials"}, auth=(settings.PAYPAL_CLIENT_ID, settings.PAYPAL_CLIENT_SECRET), timeout=20)
            r.raise_for_status()
        except httpx.HTTPError as exc:
            raise ErreurPasserelle("PayPal est injoignable ou a refusé l'authentification.") from exc
        return r.json()["access_token"]

    def creer_session(self, paiement, entreprise, email, url_succes, url_annulation, description, **_) -> SessionPaiement:
        corps = {"intent": "CAPTURE", "purchase_units": [{"reference_id": paiement.reference, "custom_id": paiement.reference, "description": description[:120],
                                                          "amount": {"currency_code": paiement.devise, "value": str(q(paiement.montant, paiement.devise))}}],
                 "payment_source": {"paypal": {"experience_context": {"return_url": url_succes, "cancel_url": url_annulation, "user_action": "PAY_NOW", "brand_name": "IAPME"}}}}
        try:
            r = httpx.post(f"{self.base}/v2/checkout/orders", json=corps, headers={"Authorization": f"Bearer {self._jeton()}", "PayPal-Request-Id": paiement.reference}, timeout=20)
            r.raise_for_status()
        except httpx.HTTPError as exc:
            raise ErreurPasserelle("PayPal a refusé la création de la commande.") from exc
        j = r.json()
        lien = next((l["href"] for l in j.get("links", []) if l.get("rel") in ("payer-action", "approve")), None)
        if not lien:
            raise ErreurPasserelle("PayPal n'a pas renvoyé de lien d'approbation.")
        return SessionPaiement(url=lien, id_externe=j["id"])

    def finaliser_retour(self, paiement, params) -> EvenementPaiement | None:
        """Retour client : capture la commande côté serveur, puis lit le résultat réel renvoyé par PayPal."""
        ordre = paiement.transaction_externe_id or params.get("token")
        if not ordre:
            return None
        try:
            r = httpx.post(f"{self.base}/v2/checkout/orders/{ordre}/capture", headers={"Authorization": f"Bearer {self._jeton()}", "Content-Type": "application/json", "PayPal-Request-Id": f"cap-{paiement.reference}"}, content=b"{}", timeout=20)
            if r.status_code == 422:      # déjà capturée : on relit la commande
                r = httpx.get(f"{self.base}/v2/checkout/orders/{ordre}", headers={"Authorization": f"Bearer {self._jeton()}"}, timeout=20)
            r.raise_for_status()
        except httpx.HTTPError as exc:
            raise ErreurPasserelle("PayPal n'a pas pu confirmer le paiement.") from exc
        j = r.json()
        unite = (j.get("purchase_units") or [{}])[0]
        capture = ((unite.get("payments") or {}).get("captures") or [{}])[0]
        ok = j.get("status") == "COMPLETED" and capture.get("status") == "COMPLETED" and unite.get("custom_id", unite.get("reference_id")) == paiement.reference
        montant = Decimal(capture["amount"]["value"]) if capture.get("amount") else None
        return EvenementPaiement(id_evenement=f"paypal-capture-{ordre}", type="capture", reference=paiement.reference, id_externe=ordre, reussi=ok,
                                 pays=((j.get("payer") or {}).get("address") or {}).get("country_code"), montant=montant, devise=(capture.get("amount") or {}).get("currency_code"))

    def lire_webhook(self, en_tetes, corps) -> EvenementPaiement | None:
        if not settings.PAYPAL_WEBHOOK_ID:
            raise SignatureInvalide("Webhook PayPal non configuré.")
        evt = json.loads(corps)
        verif = {"auth_algo": en_tetes.get("paypal-auth-algo"), "cert_url": en_tetes.get("paypal-cert-url"), "transmission_id": en_tetes.get("paypal-transmission-id"),
                 "transmission_sig": en_tetes.get("paypal-transmission-sig"), "transmission_time": en_tetes.get("paypal-transmission-time"),
                 "webhook_id": settings.PAYPAL_WEBHOOK_ID, "webhook_event": evt}
        try:
            r = httpx.post(f"{self.base}/v1/notifications/verify-webhook-signature", json=verif, headers={"Authorization": f"Bearer {self._jeton()}"}, timeout=20)
            r.raise_for_status()
        except httpx.HTTPError as exc:
            raise ErreurPasserelle("Vérification du webhook PayPal impossible.") from exc
        if r.json().get("verification_status") != "SUCCESS":
            raise SignatureInvalide("Signature PayPal invalide.")
        type_, res = evt.get("event_type", ""), evt.get("resource", {})
        if type_ not in ("PAYMENT.CAPTURE.COMPLETED", "PAYMENT.CAPTURE.DENIED", "PAYMENT.CAPTURE.DECLINED"):
            return None
        return EvenementPaiement(id_evenement=evt["id"], type=type_, reference=res.get("custom_id"), id_externe=res.get("id"), reussi=type_.endswith("COMPLETED"),
                                 montant=Decimal(res["amount"]["value"]) if res.get("amount") else None, devise=(res.get("amount") or {}).get("currency_code"))
