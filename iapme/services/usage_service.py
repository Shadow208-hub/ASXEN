"""Compteurs mensuels et contrôle des limites du plan."""
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from core.exceptions import PlanLimitException
from models.clients import Client
from models.module import ModuleEntreprise
from models.produit import Produit
from models.systeme import UsageMensuel
from models.utilisateur import Utilisateur

LIBELLES = {"produits": "produits", "clients": "clients", "utilisateurs": "utilisateurs", "pieces_mois": "documents ce mois-ci",
            "ocr_pages_mois": "pages OCR ce mois-ci", "ia_appels_mois": "requêtes IA ce mois-ci", "modules": "module(s) sectoriel(s)"}


def periode_courante() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


class UsageService:
    def __init__(self, db: Session, entreprise_id: int):
        self.db, self.eid = db, entreprise_id

    def courant(self) -> UsageMensuel:
        periode = periode_courante()
        u = self.db.execute(select(UsageMensuel).where(UsageMensuel.entreprise_id == self.eid, UsageMensuel.periode == periode)).scalar_one_or_none()
        if u is None:
            u = UsageMensuel(entreprise_id=self.eid, periode=periode)
            self.db.add(u)
            self.db.flush()
        return u

    def ajouter(self, **champs: int) -> UsageMensuel:
        u = self.courant()
        for champ, n in champs.items():
            setattr(u, champ, (getattr(u, champ) or 0) + n)
        return u

    def effectifs(self) -> dict[str, int]:
        compter = lambda modele, *cond: self.db.execute(select(func.count()).select_from(modele).where(modele.entreprise_id == self.eid, *cond)).scalar_one()
        return {
            "produits": compter(Produit, Produit.is_active.is_(True)),
            "clients": compter(Client, Client.is_active.is_(True)),
            "utilisateurs": compter(Utilisateur, Utilisateur.is_active.is_(True)),
            "modules": compter(ModuleEntreprise, ModuleEntreprise.actif.is_(True)),
        }

    def verifier(self, limites: dict, cle: str, ajout: int = 1) -> None:
        """Lève PlanLimitException si `ajout` unités dépasseraient la limite du plan."""
        maxi = limites.get(cle)
        if maxi is None:
            return
        if maxi == 0:
            raise PlanLimitException("Cette fonctionnalité n'est pas incluse dans votre plan.", code=cle)
        if cle in ("produits", "clients", "utilisateurs", "modules"):
            actuel = self.effectifs()[cle]
        else:
            u = self.courant()
            actuel = {"pieces_mois": u.pieces, "ocr_pages_mois": u.ocr_pages, "ia_appels_mois": u.ia_appels}[cle]
        if actuel + ajout > maxi:
            raise PlanLimitException(f"Limite atteinte : {maxi} {LIBELLES.get(cle, cle)} avec votre plan.", code=cle)

    def resume(self, limites: dict) -> dict:
        u, eff = self.courant(), self.effectifs()
        return {
            "periode": u.periode,
            "utilise": {**eff, "pieces_mois": u.pieces, "ocr_pages_mois": u.ocr_pages, "ia_appels_mois": u.ia_appels},
            "limites": {k: limites.get(k) for k in ("utilisateurs", "produits", "clients", "pieces_mois", "ocr_pages_mois", "ia_appels_mois", "modules")},
            "ia": {"appels": u.ia_appels, "tokens_entree": u.ia_tokens_entree, "tokens_sortie": u.ia_tokens_sortie,
                   "tokens_evites_estimes": u.ia_tokens_evites, "documents_sans_ia": u.ocr_sans_ia, "documents_ocr": u.ocr_documents,
                   "cache_hits": u.ia_cache_hits, "questions_locales": u.assistant_local},
        }
