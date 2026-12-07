"""Interface commune des passerelles de paiement.

Règle de sécurité : un paiement n'est JAMAIS marqué réussi à partir d'une valeur envoyée par le navigateur.
Il ne l'est qu'après (1) signature de webhook vérifiée, ou (2) vérification serveur-à-serveur auprès du prestataire.

Deux familles :
- avec signature (Stripe, Flutterwave, PayPal) : `lire_webhook` vérifie la signature puis normalise l'événement ;
- sans signature exploitable (Payunit, MTN MoMo, Orange Money) : la notification n'est qu'un « allez voir » — l'URL de notification
  porte une signature HMAC de NOTRE référence (`outils.url_notification`) et l'état réel est relu auprès du prestataire (`verifier_statut`).
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal


@dataclass
class SessionPaiement:
    url: str | None                     # page de paiement du prestataire ; None = paiement « poussé » sur le téléphone du client (MTN MoMo)
    id_externe: str
    instruction: str | None = None      # « push » : l'interface attend la validation du client (code PIN) en interrogeant le serveur


@dataclass
class EvenementPaiement:
    id_evenement: str
    type: str
    reference: str | None
    id_externe: str | None = None
    reussi: bool | None = None     # True = payé ; False = échoué / expiré ; None = événement à ignorer
    pays: str | None = None
    montant: Decimal | None = None
    devise: str | None = None


class ErreurPasserelle(RuntimeError):
    pass


class SignatureInvalide(PermissionError):
    pass


class Passerelle(ABC):
    code: str
    nom: str
    methodes: tuple[str, ...] = ()
    champs: tuple[str, ...] = ()                     # saisies demandées au client avant le paiement (« telephone »)
    verification_par_notification: bool = False       # True : notification non signée → on relit le statut chez le prestataire

    @abstractmethod
    def configuree(self) -> bool: ...

    def disponible_pour(self, pays: str | None) -> bool:
        return True

    def devise_debit(self, devise_entreprise: str) -> str:
        return "EUR"

    @abstractmethod
    def creer_session(self, paiement, entreprise, email: str, url_succes: str, url_annulation: str, description: str, *,
                      telephone: str | None = None, url_notification: str | None = None) -> SessionPaiement: ...

    def lire_webhook(self, en_tetes: dict[str, str], corps: bytes) -> EvenementPaiement | None:
        """Vérifie l'authenticité puis normalise l'événement. Lève SignatureInvalide si la signature est fausse."""
        return None

    def verifier_statut(self, paiement) -> EvenementPaiement | None:
        """Relit l'état réel du paiement chez le prestataire (serveur-à-serveur). None = pas encore de résultat ou non pris en charge."""
        return None

    def finaliser_retour(self, paiement, params: dict[str, str]) -> EvenementPaiement | None:
        """Appelé au retour du client (redirection) : capture / vérification côté serveur si le prestataire l'exige."""
        return None
