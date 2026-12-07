from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from core.dependencies import Ctx
from models.produit import Produit, Typeproduit
from models.stock import MotifStock
from services.crud import CrudEntreprise
from services.stock_service import StockService
from services.usage_service import UsageService


class ProduitService(CrudEntreprise[Produit]):
    modele = Produit
    champs_recherche = ("nom", "reference", "code_barres", "categorie")

    creer_produit = CrudEntreprise.creer
    get_produit_par_id = CrudEntreprise.get_par_id
    modifier_produit = CrudEntreprise.modifier
    supprimer_produit = CrudEntreprise.supprimer

    def creer_avec_stock(self, ctx: Ctx, donnees: dict, stock_initial: Decimal) -> Produit:
        UsageService(self.db, self.eid).verifier(ctx.limites, "produits")
        if donnees.get("type_produit") == Typeproduit.SERVICE:
            donnees["suivi_stock"] = False
        for k in ("reference", "code_barres"):
            if donnees.get(k) == "":
                donnees[k] = None
        try:
            p = Produit(entreprise_id=self.eid, **donnees)
            self.db.add(p)
            self.db.flush()
        except IntegrityError as exc:
            self.db.rollback()
            raise ValueError("Cette référence existe déjà.") from exc
        if stock_initial and p.suivi_stock:
            StockService(self.db, ctx.entreprise).mouvement(p, stock_initial, MotifStock.INITIAL, utilisateur_id=ctx.user.id)
        self.db.commit()
        return p

    def par_code(self, code: str) -> Produit | None:
        code = code.strip()
        return self.db.execute(self._base().where(Produit.is_active.is_(True), (Produit.code_barres == code) | (Produit.reference == code)).limit(1)).scalar_one_or_none()

    def categories(self) -> list[str]:
        return [c for (c,) in self.db.execute(select(Produit.categorie).where(Produit.entreprise_id == self.eid, Produit.categorie.is_not(None)).distinct().order_by(Produit.categorie))]

    def alertes_stock(self, limite: int = 20) -> list[Produit]:
        q = self._base().where(Produit.is_active.is_(True), Produit.suivi_stock.is_(True), Produit.seuil_alerte > 0, Produit.stock <= Produit.seuil_alerte).order_by(Produit.stock).limit(limite)
        return list(self.db.execute(q).scalars())
