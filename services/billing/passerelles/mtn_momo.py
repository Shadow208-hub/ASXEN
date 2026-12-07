"""MTN Mobile Money — Collection API (« Request to Pay »).

Le client reçoit une demande de paiement sur son téléphone et la valide avec son code PIN : il n'y a pas de page de paiement.
Documentation : momodeveloper.mtn.com — POST /collection/token/ (Basic api_user:api_key), POST /collection/v1_0/requesttopay (202 Accepted),
GET /collection/v1_0/requesttopay/{X-Reference-Id} → status PENDING | SUCCESSFUL | FAILED. Le rappel (X-Callback-Url) n'est pas signé :
il sert de déclencheur et le statut est relu auprès de MTN.
"""
import base64
import uuid
from decimal import Decimal

from core.Config import settings
from core.money import q
from .base import ErreurPasserelle, EvenementPaiement, Passerelle, SessionPaiement
from .outils import CacheJeton, appeler, json_de, msisdn

_jeton = CacheJeton()


class MtnMomo(Passerelle):
    code, nom = "mtn_momo", "MTN Mobile Money"
    methodes = ("mobile_money",)
    champs = ("telephone",)
    verification_par_notification = True

    def configuree(self) -> bool:
        return bool(settings.MTN_MOMO_SUBSCRIPTION_KEY and settings.MTN_MOMO_API_USER and settings.MTN_MOMO_API_KEY)

    def disponible_pour(self, pays) -> bool:
        return (pays or "").upper() in settings.mtn_pays

    @property
    def sandbox(self) -> bool:
        return settings.MTN_MOMO_ENV.lower() == "sandbox"

    def devise_debit(self, devise_entreprise: str) -> str:
        return "EUR" if self.sandbox else settings.MTN_MOMO_CURRENCY.upper()      # le bac à sable MTN n'accepte que l'euro

    @property
    def base(self) -> str:
        return (settings.MTN_MOMO_BASE_URL or ("https://sandbox.momodeveloper.mtn.com" if self.sandbox else "https://proxy.momoapi.mtn.com")).rstrip("/")

    @staticmethod
    def id_requete(reference: str) -> str:
        """X-Reference-Id : UUID déduit de notre référence (même paiement → même identifiant, donc aucun doublon possible)."""
        return str(uuid.uuid5(uuid.NAMESPACE_URL, f"iapme-mtn|{reference}"))

    def _token(self) -> str:
        def obtenir():
            basic = base64.b64encode(f"{settings.MTN_MOMO_API_USER}:{settings.MTN_MOMO_API_KEY}".encode()).decode()
            r = appeler("MTN MoMo", "post", f"{self.base}/collection/token/", headers={"Authorization": f"Basic {basic}", "Ocp-Apim-Subscription-Key": settings.MTN_MOMO_SUBSCRIPTION_KEY})
            j = json_de("MTN MoMo", r)
            if r.status_code >= 400 or not j.get("access_token"):
                raise ErreurPasserelle("MTN MoMo a refusé l'authentification (vérifiez la clé d'abonnement, l'utilisateur API et la clé API).")
            return j["access_token"], j.get("expires_in", 3600)
        return _jeton.obtenir(obtenir)

    def _h(self) -> dict:
        return {"Authorization": f"Bearer {self._token()}", "X-Target-Environment": settings.MTN_MOMO_ENV, "Ocp-Apim-Subscription-Key": settings.MTN_MOMO_SUBSCRIPTION_KEY}

    def creer_session(self, paiement, entreprise, email, url_succes, url_annulation, description, *, telephone=None, url_notification=None) -> SessionPaiement:
        payeur = msisdn(telephone)
        ident = self.id_requete(paiement.reference)
        entetes = {**self._h(), "X-Reference-Id": ident, "Content-Type": "application/json"}
        if url_notification and url_notification.startswith("https://"):
            entetes["X-Callback-Url"] = url_notification
        corps = {"amount": str(q(paiement.montant, paiement.devise)), "currency": paiement.devise, "externalId": paiement.reference,
                 "payer": {"partyIdType": "MSISDN", "partyId": payeur}, "payerMessage": description[:150], "payeeNote": f"IAPME {paiement.reference}"[:150]}
        r = appeler("MTN MoMo", "post", f"{self.base}/collection/v1_0/requesttopay", json=corps, headers=entetes)
        if r.status_code == 409:                      # même X-Reference-Id déjà accepté : la demande existe, on continue
            return SessionPaiement(url=None, id_externe=ident, instruction="push")
        if r.status_code != 202:
            code = json_de("MTN MoMo", r).get("code", "")
            raise ErreurPasserelle(f"MTN MoMo a refusé la demande{(' (' + str(code) + ')') if code else ''}. Vérifiez le numéro MTN saisi.")
        return SessionPaiement(url=None, id_externe=ident, instruction="push")

    def verifier_statut(self, paiement) -> EvenementPaiement | None:
        ident = paiement.transaction_externe_id or self.id_requete(paiement.reference)
        r = appeler("MTN MoMo", "get", f"{self.base}/collection/v1_0/requesttopay/{ident}", headers=self._h())
        if r.status_code == 404:
            return None
        if r.status_code >= 400:
            raise ErreurPasserelle("MTN MoMo a refusé la vérification du paiement.")
        j = json_de("MTN MoMo", r)
        if j.get("externalId") and str(j["externalId"]) != paiement.reference:
            raise ErreurPasserelle("MTN MoMo a répondu pour une autre transaction.")
        statut = str(j.get("status") or "").upper()
        if statut == "SUCCESSFUL":
            try:
                montant = Decimal(str(j["amount"])) if j.get("amount") is not None else None
            except ArithmeticError:
                montant = None
            return EvenementPaiement(id_evenement=f"mtn-{ident}-ok", type="requesttopay", reference=paiement.reference, id_externe=str(j.get("financialTransactionId") or ident),
                                     reussi=True, montant=montant, devise=j.get("currency"))
        if statut == "FAILED":
            return EvenementPaiement(id_evenement=f"mtn-{ident}-ko", type="requesttopay", reference=paiement.reference, id_externe=ident, reussi=False)
        return None

    def finaliser_retour(self, paiement, params) -> EvenementPaiement | None:
        return self.verifier_statut(paiement)
