"""Payunit (Cameroun : MTN MoMo, Orange Money, Express Union, cartes…) — page de paiement hébergée.

Documentation : developer.payunit.net — POST /api/gateway/initialize (en-têtes `Authorization: Basic base64(api_user:api_password)`, `x-api-key`, `mode`),
puis GET /api/gateway/paymentstatus/{transaction_id} (statuts PENDING / SUCCESS / FAILED / CANCELLED). Le contenu de la notification `notify_url` n'est pas
documenté et n'est pas signé : on s'en sert uniquement comme déclencheur et l'état réel est relu auprès de Payunit.
"""
import base64
from decimal import Decimal

from core.Config import settings
from core.money import q
from .base import ErreurPasserelle, EvenementPaiement, Passerelle, SessionPaiement
from .outils import appeler, json_de


class Payunit(Passerelle):
    code, nom = "payunit", "Payunit"
    methodes = ("mobile_money", "carte")
    verification_par_notification = True

    def configuree(self) -> bool:
        return bool(settings.PAYUNIT_API_USER and settings.PAYUNIT_API_PASSWORD and settings.PAYUNIT_API_KEY)

    def disponible_pour(self, pays) -> bool:
        return (pays or "").upper() in settings.payunit_pays

    def devise_debit(self, devise_entreprise: str) -> str:
        return "XAF"

    def _h(self) -> dict:
        jeton = base64.b64encode(f"{settings.PAYUNIT_API_USER}:{settings.PAYUNIT_API_PASSWORD}".encode()).decode()
        return {"Authorization": f"Basic {jeton}", "x-api-key": settings.PAYUNIT_API_KEY, "mode": "live" if settings.PAYUNIT_MODE.lower() == "live" else "test", "Content-Type": "application/json"}

    @property
    def base(self) -> str:
        return settings.PAYUNIT_BASE_URL.rstrip("/")

    def creer_session(self, paiement, entreprise, email, url_succes, url_annulation, description, *, telephone=None, url_notification=None) -> SessionPaiement:
        if not url_succes.startswith("https://"):
            raise ErreurPasserelle("Payunit exige des adresses HTTPS : l'application doit être publiée en HTTPS (variable PUBLIC_URL).")
        corps = {"total_amount": int(q(paiement.montant, paiement.devise)), "currency": paiement.devise, "transaction_id": paiement.reference,
                 "return_url": url_succes, "payment_country": (entreprise.pays or "CM").upper(), "description": description[:120], "name": entreprise.nom[:80]}
        if url_notification:
            corps["notify_url"] = url_notification
        r = appeler("Payunit", "post", f"{self.base}/api/gateway/initialize", json=corps, headers=self._h())
        j = json_de("Payunit", r)
        data = j.get("data") if isinstance(j.get("data"), dict) else {}
        lien = data.get("transaction_url") or data.get("redirect") or data.get("url")
        if r.status_code >= 400 or not lien or not str(lien).startswith("https://"):
            raise ErreurPasserelle(f"Payunit a refusé la demande de paiement{(' : ' + str(j['message'])[:120]) if j.get('message') else ''}.")
        return SessionPaiement(url=str(lien), id_externe=str(data.get("transaction_id") or paiement.reference))

    def verifier_statut(self, paiement) -> EvenementPaiement | None:
        r = appeler("Payunit", "get", f"{self.base}/api/gateway/paymentstatus/{paiement.reference}", headers=self._h())
        if r.status_code == 404:
            return None
        if r.status_code >= 400:
            raise ErreurPasserelle("Payunit a refusé la vérification du paiement.")
        data = json_de("Payunit", r).get("data")
        data = data if isinstance(data, dict) else {}
        if data.get("transaction_id") and str(data["transaction_id"]) != paiement.reference:
            raise ErreurPasserelle("Payunit a répondu pour une autre transaction.")
        statut = str(data.get("transaction_status") or "").upper()
        if statut == "SUCCESS":
            try:
                montant = Decimal(str(data["transaction_amount"])) if data.get("transaction_amount") is not None else None
            except ArithmeticError:
                montant = None
            return EvenementPaiement(id_evenement=f"payunit-{paiement.reference}-success", type="statut", reference=paiement.reference, id_externe=paiement.reference,
                                     reussi=True, montant=montant, devise=(data.get("transaction_currency") or None))
        if statut in ("FAILED", "CANCELLED"):
            return EvenementPaiement(id_evenement=f"payunit-{paiement.reference}-{statut.lower()}", type="statut", reference=paiement.reference, id_externe=paiement.reference, reussi=False)
        return None

    def finaliser_retour(self, paiement, params) -> EvenementPaiement | None:
        return self.verifier_statut(paiement)         # la redirection du navigateur ne prouve rien : on relit le statut chez Payunit
