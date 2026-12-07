"""Garde-fous de consommation IA : quota du plan, cache par empreinte, compteurs de tokens."""
import hashlib
from sqlalchemy import select

from core.dependencies import Ctx
from models.systeme import CacheIA
from services.ia.fournisseur import Reponse
from services.usage_service import UsageService


def empreinte(*morceaux: str) -> str:
    h = hashlib.sha256()
    for m in morceaux:
        h.update(m.encode("utf-8"))
        h.update(b"\x00")
    return h.hexdigest()


class BudgetIA:
    def __init__(self, ctx: Ctx):
        self.ctx, self.db = ctx, ctx.db
        self.usage = UsageService(ctx.db, ctx.entreprise.id)

    def autoriser(self) -> None:
        """Lève PlanLimitException si le quota mensuel d'appels IA est épuisé (ou si le plan n'inclut pas l'IA)."""
        self.usage.verifier(self.ctx.limites, "ia_appels_mois")

    def depuis_cache(self, cle: str) -> str | None:
        ligne = self.db.execute(select(CacheIA).where(CacheIA.entreprise_id == self.ctx.entreprise.id, CacheIA.cle == cle)).scalar_one_or_none()
        if ligne is not None:
            self.usage.ajouter(ia_cache_hits=1)
            return ligne.reponse
        return None

    def memoriser(self, cle: str, reponse: str) -> None:
        self.db.add(CacheIA(entreprise_id=self.ctx.entreprise.id, cle=cle, reponse=reponse))

    def enregistrer(self, rep: Reponse) -> None:
        self.usage.ajouter(ia_appels=1, ia_tokens_entree=rep.tokens_entree, ia_tokens_sortie=rep.tokens_sortie)
