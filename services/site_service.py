"""Établissements et entrepôts (noyau). Le transfert entre entrepôts relève du module Commerce (voir commerce_service)."""
from decimal import Decimal

from sqlalchemy import func, select

from core.exceptions import ErreurMetier
from core.money import q_qte
from models.produit import Produit, Typeproduit
from models.site import Entrepot, Etablissement, StockEntrepot, TYPES_ETABLISSEMENT
from services.crud import CrudEntreprise

NOM_PRINCIPAL = {"fr": "Entrepôt principal", "en": "Main warehouse", "es": "Almacén principal", "pt": "Armazém principal"}


class EtablissementService(CrudEntreprise[Etablissement]):
    modele = Etablissement
    champs_recherche = ("nom", "ville")

    def verifier_type(self, donnees: dict) -> dict:
        t = donnees.get("type_etablissement")
        if t is not None and t not in TYPES_ETABLISSEMENT:
            raise ErreurMetier("Type d'établissement inconnu.")
        return donnees

    def valider_rattachement(self, etablissement_id: int | None) -> None:
        if etablissement_id is not None and self.get_par_id(etablissement_id) is None:
            raise ErreurMetier("Établissement introuvable.")


class EntrepotService(CrudEntreprise[Entrepot]):
    modele = Entrepot

    def __init__(self, db, entreprise_id: int, langue: str = "fr"):
        super().__init__(db, entreprise_id)
        self.langue = langue

    def principal(self) -> Entrepot:
        e = self.db.execute(self._base().where(Entrepot.principal.is_(True))).scalars().first()
        if e is None:
            e = Entrepot(entreprise_id=self.eid, nom=NOM_PRINCIPAL.get(self.langue, NOM_PRINCIPAL["fr"]), principal=True)
            self.db.add(e)
            self.db.commit()
            self.db.refresh(e)
        return e

    def _ordre(self):
        return Entrepot.principal.desc(), Entrepot.nom

    def exiger_nom_libre(self, nom: str, sauf_id: int | None = None) -> None:
        """Deux entrepôts d'une même entreprise ne portent pas le même nom (sans tenir compte de la casse)."""
        req = select(Entrepot.id).where(Entrepot.entreprise_id == self.eid, Entrepot.is_active.is_(True), func.lower(Entrepot.nom) == nom.strip().lower())
        if sauf_id is not None:
            req = req.where(Entrepot.id != sauf_id)
        if self.db.execute(req.limit(1)).first() is not None:
            raise ErreurMetier("Un entrepôt porte déjà ce nom.")

    def lister_avec_totaux(self) -> list[dict]:
        self.principal()
        entrepots, _ = self.lister(limite=200)
        secondaires = dict(self.db.execute(
            select(StockEntrepot.entrepot_id, func.coalesce(func.sum(StockEntrepot.quantite * Produit.prix_achat), 0))
            .join(Produit, Produit.id == StockEntrepot.produit_id).where(StockEntrepot.entreprise_id == self.eid).group_by(StockEntrepot.entrepot_id)).all())
        nb = dict(self.db.execute(select(StockEntrepot.entrepot_id, func.count()).where(StockEntrepot.entreprise_id == self.eid, StockEntrepot.quantite != 0)
                                  .group_by(StockEntrepot.entrepot_id)).all())
        total_valeur = Decimal(self.db.execute(select(func.coalesce(func.sum(Produit.stock * Produit.prix_achat), 0)).where(
            Produit.entreprise_id == self.eid, Produit.is_active.is_(True), Produit.suivi_stock.is_(True))).scalar_one() or 0)
        reste = total_valeur - sum((Decimal(v or 0) for v in secondaires.values()), Decimal(0))
        sortie = []
        for e in entrepots:
            valeur = reste if e.principal else Decimal(secondaires.get(e.id, 0) or 0)
            sortie.append({"entrepot": e, "valeur_stock": valeur, "nb_references": nb.get(e.id) if not e.principal else None})
        return sortie

    def stock_de(self, entrepot_id: int, q: str | None = None, limite: int = 200) -> list[dict]:
        e = self.get_par_id(entrepot_id)
        if e is None:
            raise ErreurMetier("Entrepôt introuvable.")
        base = select(Produit).where(Produit.entreprise_id == self.eid, Produit.is_active.is_(True), Produit.suivi_stock.is_(True), Produit.type_produit == Typeproduit.PRODUIT)
        if q:
            base = base.where(Produit.nom.ilike(f"%{q.strip()}%"))
        produits = self.db.execute(base.order_by(Produit.nom).limit(limite)).scalars().all()
        ids = [p.id for p in produits]
        lignes = {}
        if ids:
            lignes = {(r.entrepot_id, r.produit_id): Decimal(r.quantite) for r in self.db.execute(select(StockEntrepot).where(StockEntrepot.produit_id.in_(ids))).scalars()}
        autres: dict[int, Decimal] = {}
        for (_, pid), qte in lignes.items():
            autres[pid] = autres.get(pid, Decimal(0)) + qte
        sortie = []
        for p in produits:
            qte = Decimal(p.stock or 0) - autres.get(p.id, Decimal(0)) if e.principal else lignes.get((e.id, p.id), Decimal(0))
            sortie.append({"produit_id": p.id, "nom": p.nom, "unite": p.unite, "quantite": q_qte(qte), "seuil_alerte": p.seuil_alerte})
        return sortie

    def stock_produit(self, produit_id: int) -> list[dict]:
        p = self.db.execute(select(Produit).where(Produit.id == produit_id, Produit.entreprise_id == self.eid)).scalar_one_or_none()
        if p is None:
            raise ErreurMetier("Produit introuvable.")
        self.principal()
        lignes = {r.entrepot_id: Decimal(r.quantite) for r in self.db.execute(select(StockEntrepot).where(StockEntrepot.produit_id == produit_id)).scalars()}
        entrepots, _ = self.lister(limite=200)
        total_autres = sum(lignes.values(), Decimal(0))
        return [{"entrepot_id": e.id, "nom": e.nom, "principal": e.principal,
                 "quantite": q_qte(Decimal(p.stock or 0) - total_autres) if e.principal else q_qte(lignes.get(e.id, 0))} for e in entrepots]

    def supprimer(self, obj_id: int) -> bool:
        e = self.get_par_id(obj_id)
        if e is None:
            return False
        if e.principal:
            raise ErreurMetier("L'entrepôt principal ne peut pas être supprimé.")
        if self.db.execute(select(func.count()).select_from(StockEntrepot).where(StockEntrepot.entrepot_id == e.id, StockEntrepot.quantite != 0)).scalar_one():
            raise ErreurMetier("Cet entrepôt contient encore du stock : transférez-le d'abord.")
        e.is_active = False
        self.db.commit()
        return True
