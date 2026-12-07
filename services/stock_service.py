"""Stock : chaque variation passe par `mouvement()` qui met à jour le produit ET écrit le journal.

Multi-entrepôts : `Produit.stock` est le total. Un mouvement peut cibler un entrepôt ; seuls les entrepôts secondaires
ont une ligne `StockEntrepot` (le principal est dérivé : total − somme des secondaires)."""
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from core.exceptions import ErreurMetier
from core.money import q_qte
from models.entreprise import Entreprise
from models.produit import Produit, Typeproduit
from models.site import Entrepot, StockEntrepot
from models.stock import MotifStock, MouvementStock


class StockService:
    def __init__(self, db: Session, entreprise: Entreprise):
        self.db, self.entreprise = db, entreprise
        self._entrepots: dict[int, Entrepot] = {}

    # ------------------------------------------------------------------ entrepôts
    def entrepot(self, entrepot_id: int) -> Entrepot:
        e = self._entrepots.get(entrepot_id)
        if e is None:
            e = self.db.execute(select(Entrepot).where(Entrepot.id == entrepot_id, Entrepot.entreprise_id == self.entreprise.id, Entrepot.is_active.is_(True))).scalar_one_or_none()
            if e is None:
                raise ErreurMetier("Entrepôt introuvable.")
            self._entrepots[entrepot_id] = e
        return e

    def somme_secondaires(self, produit_id: int) -> Decimal:
        return Decimal(self.db.execute(select(func.coalesce(func.sum(StockEntrepot.quantite), 0)).where(StockEntrepot.produit_id == produit_id)).scalar_one() or 0)

    def disponible(self, produit: Produit, entrepot: Entrepot) -> Decimal:
        """Quantité disponible dans un entrepôt (le principal est dérivé du total)."""
        if entrepot.principal:
            return q_qte(Decimal(produit.stock or 0) - self.somme_secondaires(produit.id))
        ligne = self.db.execute(select(StockEntrepot).where(StockEntrepot.entrepot_id == entrepot.id, StockEntrepot.produit_id == produit.id)).scalar_one_or_none()
        return q_qte(Decimal(ligne.quantite) if ligne else 0)

    def _ligne(self, produit: Produit, entrepot: Entrepot) -> StockEntrepot:
        ligne = self.db.execute(select(StockEntrepot).where(StockEntrepot.entrepot_id == entrepot.id, StockEntrepot.produit_id == produit.id)).scalar_one_or_none()
        if ligne is None:
            ligne = StockEntrepot(entreprise_id=self.entreprise.id, entrepot_id=entrepot.id, produit_id=produit.id, quantite=Decimal(0))
            self.db.add(ligne)
            self.db.flush()
        return ligne

    # ------------------------------------------------------------------ mouvements
    def mouvement(self, produit: Produit, delta: Decimal, motif: MotifStock, piece_id: int | None = None,
                  note: str | None = None, utilisateur_id: int | None = None, entrepot_id: int | None = None) -> MouvementStock | None:
        if produit.type_produit == Typeproduit.SERVICE or not produit.suivi_stock:
            return None
        delta = q_qte(delta)
        nouveau = q_qte(Decimal(produit.stock or 0) + delta)
        sortie = motif in (MotifStock.VENTE, MotifStock.AJUSTEMENT)
        if nouveau < 0 and not self.entreprise.stock_negatif and sortie:
            raise ValueError(f"Stock insuffisant pour « {produit.nom} » (disponible : {produit.stock}).")
        if entrepot_id is not None:
            ent = self.entrepot(entrepot_id)
            if delta < 0 and not self.entreprise.stock_negatif and sortie and self.disponible(produit, ent) + delta < 0:
                raise ValueError(f"Stock insuffisant pour « {produit.nom} » dans l'entrepôt « {ent.nom} » (disponible : {self.disponible(produit, ent)}).")
            if not ent.principal:
                ligne = self._ligne(produit, ent)
                ligne.quantite = q_qte(Decimal(ligne.quantite) + delta)
        produit.stock = nouveau
        mv = MouvementStock(entreprise_id=self.entreprise.id, produit_id=produit.id, delta=delta, stock_apres=nouveau,
                            motif=motif, piece_id=piece_id, note=note, utilisateur_id=utilisateur_id, entrepot_id=entrepot_id)
        self.db.add(mv)
        return mv

    def ajuster(self, produit_id: int, delta: Decimal | None, nouveau_stock: Decimal | None, motif: str,
                note: str | None, utilisateur_id: int | None) -> Produit | None:
        p = self.db.execute(select(Produit).where(Produit.id == produit_id, Produit.entreprise_id == self.entreprise.id)).scalar_one_or_none()
        if p is None:
            return None
        if delta is None and nouveau_stock is None:
            raise ValueError("Indiquez une variation ou un stock compté.")
        try:
            m = MotifStock(motif)
        except ValueError:
            m = MotifStock.AJUSTEMENT
        if nouveau_stock is not None:
            delta, m = Decimal(nouveau_stock) - Decimal(p.stock or 0), MotifStock.INVENTAIRE
        if delta == 0:
            return p
        self.mouvement(p, Decimal(delta), m, note=note, utilisateur_id=utilisateur_id)
        self.db.commit()
        self.db.refresh(p)
        return p

    def lister_mouvements(self, produit_id: int | None = None, limite: int = 50, decalage: int = 0) -> list[MouvementStock]:
        q = select(MouvementStock).where(MouvementStock.entreprise_id == self.entreprise.id)
        if produit_id:
            q = q.where(MouvementStock.produit_id == produit_id)
        return list(self.db.execute(q.order_by(MouvementStock.id.desc()).limit(limite).offset(decalage)).scalars())
