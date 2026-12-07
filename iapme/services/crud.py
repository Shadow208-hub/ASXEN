"""CRUD génériques filtrés par entreprise. Les services d'entités (ClientService, ProduitService…) en héritent
et conservent les noms de méthodes historiques du projet : creer_*, get_*_par_id, lister_*, modifier_*, supprimer_*."""
from typing import Generic, TypeVar

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

T = TypeVar("T")


class CrudEntreprise(Generic[T]):
    modele: type[T]
    champs_recherche: tuple[str, ...] = ("nom",)
    suppression_logique = True

    def __init__(self, db: Session, entreprise_id: int):
        self.db, self.eid = db, entreprise_id

    def _base(self):
        return select(self.modele).where(self.modele.entreprise_id == self.eid)

    def get_par_id(self, obj_id: int) -> T | None:
        return self.db.execute(self._base().where(self.modele.id == obj_id)).scalar_one_or_none()

    def lister(self, q: str | None = None, limite: int = 50, decalage: int = 0, actifs: bool = True, extra=()) -> tuple[list[T], int]:
        cond = list(extra)
        if actifs and hasattr(self.modele, "is_active"):
            cond.append(self.modele.is_active.is_(True))
        if q:
            motif = f"%{q.strip()}%"
            cond.append(or_(*[getattr(self.modele, c).ilike(motif) for c in self.champs_recherche]))
        base = self._base().where(*cond)
        total = self.db.execute(select(func.count()).select_from(base.subquery())).scalar_one()
        lignes = self.db.execute(base.order_by(*(self._ordre() if isinstance(self._ordre(), tuple) else (self._ordre(),))).limit(limite).offset(decalage)).scalars().all()
        return list(lignes), total

    def _ordre(self):
        return self.modele.nom

    def creer(self, donnees: dict) -> T:
        obj = self.modele(entreprise_id=self.eid, **donnees)
        self.db.add(obj)
        self.db.commit()
        self.db.refresh(obj)
        return obj

    def modifier(self, obj_id: int, donnees: dict) -> T | None:
        obj = self.get_par_id(obj_id)
        if obj is None:
            return None
        for k, v in donnees.items():
            setattr(obj, k, v)
        self.db.commit()
        self.db.refresh(obj)
        return obj

    def supprimer(self, obj_id: int) -> bool:
        obj = self.get_par_id(obj_id)
        if obj is None:
            return False
        if self.suppression_logique and hasattr(obj, "is_active"):
            obj.is_active = False        # on garde l'historique (factures liées)
        else:
            self.db.delete(obj)
        self.db.commit()
        return True
