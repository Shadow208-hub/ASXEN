"""Passerelle de test intégrée (développement / démonstration). Désactivée automatiquement en production."""
from core.Config import settings
from .base import EvenementPaiement, Passerelle, SessionPaiement


class Sandbox(Passerelle):
    code, nom = "sandbox", "Paiement test"
    methodes = ("test",)

    def configuree(self) -> bool:
        return settings.SANDBOX_PAYMENTS_ENABLED and not settings.is_production

    def creer_session(self, paiement, entreprise, email, url_succes, url_annulation, description, **_) -> SessionPaiement:
        return SessionPaiement(url=f"{settings.PUBLIC_URL.rstrip('/')}/api/v1/billing/sandbox/{paiement.reference}", id_externe=f"sbx_{paiement.reference}")

    def lire_webhook(self, en_tetes, corps) -> EvenementPaiement | None:
        return None      # le bac à sable passe par sa propre page de confirmation, jamais par un webhook public
