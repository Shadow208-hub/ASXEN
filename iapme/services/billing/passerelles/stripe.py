"""Stripe Checkout (cartes, Apple Pay / Google Pay, SEPA et autres moyens activés dans votre tableau de bord)."""
import hmac
import json
import time
from decimal import Decimal

import httpx

from core.Config import settings
from core.money import decimales, q
from core.security import security
from .base import ErreurPasserelle, EvenementPaiement, Passerelle, SessionPaiement, SignatureInvalide


class Stripe(Passerelle):
    code, nom = "stripe", "Stripe"
    methodes = ("carte", "apple_pay", "google_pay", "sepa", "wallets")
    API = "https://api.stripe.com/v1"
    TOLERANCE = 300

    def configuree(self) -> bool:
        return bool(settings.STRIPE_ENABLED and settings.STRIPE_SECRET_KEY and settings.STRIPE_WEBHOOK_SECRET)

    def creer_session(self, paiement, entreprise, email, url_succes, url_annulation, description, **_) -> SessionPaiement:
        devise = paiement.devise.lower()
        unites = int(q(paiement.montant, paiement.devise) * (10 ** decimales(paiement.devise)))
        data = {
            "mode": "payment", "success_url": url_succes, "cancel_url": url_annulation, "client_reference_id": paiement.reference,
            "customer_email": email, "billing_address_collection": "required", "metadata[reference]": paiement.reference,
            "line_items[0][quantity]": "1", "line_items[0][price_data][currency]": devise, "line_items[0][price_data][unit_amount]": str(unites),
            "line_items[0][price_data][product_data][name]": description,
        }
        try:
            r = httpx.post(f"{self.API}/checkout/sessions", data=data, headers={"Authorization": f"Bearer {settings.STRIPE_SECRET_KEY}"}, timeout=20)
            r.raise_for_status()
        except httpx.HTTPError as exc:
            raise ErreurPasserelle("Stripe est injoignable ou a refusé la requête.") from exc
        j = r.json()
        return SessionPaiement(url=j["url"], id_externe=j["id"])

    def lire_webhook(self, en_tetes, corps) -> EvenementPaiement | None:
        secret = settings.STRIPE_WEBHOOK_SECRET
        if not secret:
            raise SignatureInvalide("Webhook Stripe non configuré.")
        entete = en_tetes.get("stripe-signature", "")
        parties = dict(p.split("=", 1) for p in entete.split(",") if "=" in p)
        horodatage = parties.get("t", "")
        signatures = [v for k, v in (p.split("=", 1) for p in entete.split(",") if "=" in p) if k == "v1"]
        if not horodatage.isdigit() or abs(time.time() - int(horodatage)) > self.TOLERANCE:
            raise SignatureInvalide("Horodatage Stripe invalide ou expiré.")
        attendue = security.hmac_sha256(secret, f"{horodatage}.".encode() + corps)
        if not any(hmac.compare_digest(attendue, s) for s in signatures):
            raise SignatureInvalide("Signature Stripe invalide.")
        evt = json.loads(corps)
        obj = evt.get("data", {}).get("object", {})
        type_ = evt.get("type", "")
        if type_ in ("checkout.session.completed", "checkout.session.async_payment_succeeded"):
            reussi = obj.get("payment_status") == "paid"
            if not reussi:           # paiement asynchrone (SEPA…) : on attend la confirmation
                return None
        elif type_ in ("checkout.session.async_payment_failed", "checkout.session.expired"):
            reussi = False
        else:
            return None
        montant = Decimal(obj["amount_total"]) / (10 ** decimales((obj.get("currency") or "eur").upper())) if obj.get("amount_total") is not None else None
        return EvenementPaiement(id_evenement=evt["id"], type=type_, reference=obj.get("client_reference_id") or obj.get("metadata", {}).get("reference"),
                                 id_externe=obj.get("id"), reussi=reussi, pays=((obj.get("customer_details") or {}).get("address") or {}).get("country"),
                                 montant=montant, devise=(obj.get("currency") or "").upper() or None)
