"""Module Agriculture : exploitations, parcelles, saisons, cultures, opérations (intrants prélevés sur le stock), récoltes (lots traçables),
coût de production, rendement, estimation et traçabilité. Les montants sont dans la devise de l'entreprise."""
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select

from core.dependencies import Ctx
from core.exceptions import ErreurMetier
from core.money import d, q, q_qte
from core.temps import aujourdhui
from models.agriculture import (Culture, Exploitation, OperationAgricole, Parcelle, Recolte, SaisonAgricole, STATUTS_CULTURE, TYPES_OPERATION)
from models.produit import Produit
from models.stock import MotifStock
from schemas.agriculture import CultureIn, CultureUpdate, OperationIn, RecolteIn
from services.numerotation import prochain_code
from services.stock_service import StockService

f = lambda x: float(x) if x is not None else None


class AgricultureService:
    def __init__(self, ctx: Ctx):
        self.ctx, self.db, self.ent, self.eid = ctx, ctx.db, ctx.entreprise, ctx.entreprise.id
        self.stock = StockService(ctx.db, ctx.entreprise)

    # ------------------------------------------------------------------ accès
    def get(self, modele, obj_id: int | None):
        if obj_id is None:
            return None
        return self.db.execute(select(modele).where(modele.id == obj_id, modele.entreprise_id == self.eid)).scalar_one_or_none()

    def _exiger(self, modele, obj_id: int, nom: str):
        o = self.get(modele, obj_id)
        if o is None:
            raise ErreurMetier(f"{nom} introuvable.")
        return o

    def _produit(self, produit_id: int | None) -> Produit | None:
        if produit_id is None:
            return None
        p = self.db.execute(select(Produit).where(Produit.id == produit_id, Produit.entreprise_id == self.eid)).scalar_one_or_none()
        if p is None:
            raise ErreurMetier("Produit introuvable.")
        return p

    def _mouvement(self, produit: Produit, delta: Decimal, motif: MotifStock, note: str, entrepot_id: int | None) -> None:
        try:
            self.stock.mouvement(produit, delta, motif, note=note[:255], utilisateur_id=self.ctx.user.id, entrepot_id=entrepot_id)
        except ErreurMetier:
            raise
        except ValueError as exc:
            raise ErreurMetier(str(exc)) from exc

    # ------------------------------------------------------------------ cultures
    def creer_culture(self, data: CultureIn) -> Culture:
        parcelle = self._exiger(Parcelle, data.parcelle_id, "Parcelle")
        if data.saison_id is not None:
            self._exiger(SaisonAgricole, data.saison_id, "Saison")
        self._produit(data.produit_id)
        c = Culture(entreprise_id=self.eid, parcelle_id=parcelle.id, saison_id=data.saison_id, nom=data.nom.strip(), variete=data.variete, produit_id=data.produit_id,
                    superficie_ha=data.superficie_ha if data.superficie_ha is not None else parcelle.superficie_ha, date_semis=data.date_semis,
                    date_recolte_prevue=data.date_recolte_prevue, rendement_prevu_ha=data.rendement_prevu_ha, notes=data.notes, statut="planifiee")
        self.db.add(c)
        self.db.flush()
        self.ctx.journaliser("culture.creee", "culture", c.id, c.nom)
        self.db.commit()
        return c

    def modifier_culture(self, culture_id: int, data: CultureUpdate) -> Culture | None:
        c = self.get(Culture, culture_id)
        if c is None:
            return None
        champs = data.model_dump(exclude_unset=True)
        if champs.get("saison_id") is not None:
            self._exiger(SaisonAgricole, champs["saison_id"], "Saison")
        if champs.get("produit_id") is not None:
            self._produit(champs["produit_id"])
        for k, v in champs.items():
            setattr(c, k, v)
        self.ctx.journaliser("culture.modifiee", "culture", c.id, c.nom)
        self.db.commit()
        return c

    # ------------------------------------------------------------------ opérations
    def ajouter_operation(self, culture_id: int, data: OperationIn) -> OperationAgricole:
        c = self._exiger(Culture, culture_id, "Culture")
        if data.type_operation not in TYPES_OPERATION:
            raise ErreurMetier("Type d'opération inconnu.")
        if (data.produit_id is None) != (data.quantite is None):
            raise ErreurMetier("Indiquez à la fois l'intrant et la quantité utilisée.")
        jour = data.date_operation or aujourdhui(self.ent.fuseau)
        cout_intrants = Decimal(0)
        produit = self._produit(data.produit_id)
        if produit is not None:
            qte = q_qte(data.quantite)
            cout_intrants = q(qte * d(produit.prix_achat), self.ent.devise)
            self._mouvement(produit, -qte, MotifStock.AJUSTEMENT, f"Opération agricole : {data.type_operation} — {c.nom}", data.entrepot_id)
        op = OperationAgricole(entreprise_id=self.eid, culture_id=c.id, type_operation=data.type_operation, date_operation=jour, description=data.description,
                               produit_id=data.produit_id, quantite=data.quantite, entrepot_id=data.entrepot_id, cout_intrants=cout_intrants,
                               cout_autres=q(data.cout_autres, self.ent.devise), cree_par=self.ctx.user.id)
        self.db.add(op)
        if c.statut == "planifiee":
            c.statut = "en_cours"
        if data.type_operation == "semis" and c.date_semis is None:
            c.date_semis = jour
        self.db.flush()
        self.ctx.journaliser("operation.creee", "culture", c.id, data.type_operation)
        self.db.commit()
        return op

    def supprimer_operation(self, operation_id: int) -> bool:
        op = self.get(OperationAgricole, operation_id)
        if op is None:
            return False
        if op.produit_id and op.quantite:
            produit = self.db.get(Produit, op.produit_id)
            if produit is not None:
                self._mouvement(produit, d(op.quantite), MotifStock.ANNULATION, f"Annulation d'opération agricole #{op.id}", op.entrepot_id)
        self.db.delete(op)
        self.ctx.journaliser("operation.supprimee", "culture", op.culture_id)
        self.db.commit()
        return True

    # ------------------------------------------------------------------ récoltes
    def ajouter_recolte(self, culture_id: int, data: RecolteIn) -> Recolte:
        c = self._exiger(Culture, culture_id, "Culture")
        if data.perte > data.quantite:
            raise ErreurMetier("Les pertes ne peuvent pas dépasser la quantité récoltée.")
        jour = data.date_recolte or aujourdhui(self.ent.fuseau)
        net = q_qte(data.quantite - data.perte)
        produit = self._produit(c.produit_id)
        if data.stocker and produit is None:
            raise ErreurMetier("Reliez la culture à un produit du catalogue pour stocker la récolte.")
        lot = prochain_code(self.db, self.eid, "lot", "LOT", jour)
        r = Recolte(entreprise_id=self.eid, culture_id=c.id, lot=lot, date_recolte=jour, quantite=q_qte(data.quantite), perte=q_qte(data.perte), unite=data.unite or (produit.unite if produit else None),
                    qualite=data.qualite, entrepot_id=data.entrepot_id, stocke=bool(data.stocker and net > 0), notes=data.notes, cree_par=self.ctx.user.id)
        self.db.add(r)
        if r.stocke:
            self._mouvement(produit, net, MotifStock.AJUSTEMENT, f"Récolte {lot} — {c.nom}", data.entrepot_id)
        c.statut = "recoltee" if data.cloturer else ("en_cours" if c.statut == "planifiee" else c.statut)
        self.db.flush()
        self.ctx.journaliser("recolte.creee", "culture", c.id, lot)
        self.db.commit()
        return r

    def supprimer_recolte(self, recolte_id: int) -> bool:
        r = self.get(Recolte, recolte_id)
        if r is None:
            return False
        if r.stocke:
            c = self.db.get(Culture, r.culture_id)
            produit = self.db.get(Produit, c.produit_id) if c and c.produit_id else None
            if produit is not None:
                self._mouvement(produit, -q_qte(d(r.quantite) - d(r.perte)), MotifStock.ANNULATION, f"Annulation de la récolte {r.lot}", r.entrepot_id)
        self.db.delete(r)
        self.ctx.journaliser("recolte.supprimee", "culture", r.culture_id, r.lot)
        self.db.commit()
        return True

    # ------------------------------------------------------------------ calculs
    def _totaux(self, culture_ids: list[int] | None = None) -> dict[int, dict]:
        """Coûts et récoltes agrégés par culture."""
        t: dict[int, dict] = {}
        filtre_op = [OperationAgricole.entreprise_id == self.eid] + ([OperationAgricole.culture_id.in_(culture_ids)] if culture_ids is not None else [])
        for cid, ci, ca in self.db.execute(select(OperationAgricole.culture_id, func.sum(OperationAgricole.cout_intrants), func.sum(OperationAgricole.cout_autres)).where(*filtre_op)
                                           .group_by(OperationAgricole.culture_id)).all():
            t.setdefault(cid, {})["intrants"], t[cid]["autres"] = d(ci), d(ca)
        filtre_r = [Recolte.entreprise_id == self.eid] + ([Recolte.culture_id.in_(culture_ids)] if culture_ids is not None else [])
        for cid, br, pe in self.db.execute(select(Recolte.culture_id, func.sum(Recolte.quantite), func.sum(Recolte.perte)).where(*filtre_r).group_by(Recolte.culture_id)).all():
            t.setdefault(cid, {})["brute"], t[cid]["pertes"] = d(br), d(pe)
        return t

    def bilan(self, c: Culture, totaux: dict | None = None) -> dict:
        t = totaux if totaux is not None else self._totaux([c.id]).get(c.id, {})
        intrants, autres = t.get("intrants", Decimal(0)), t.get("autres", Decimal(0))
        brute, pertes = t.get("brute", Decimal(0)), t.get("pertes", Decimal(0))
        net, cout, sup = brute - pertes, intrants + autres, d(c.superficie_ha)
        return {"cout_intrants": f(q(intrants, self.ent.devise)), "cout_autres": f(q(autres, self.ent.devise)), "cout_total": f(q(cout, self.ent.devise)),
                "recolte_brute": f(brute), "pertes": f(pertes), "recolte_nette": f(net), "taux_perte_pct": f(round(pertes / brute * 100, 1)) if brute > 0 else None,
                "rendement_ha": f(round(net / sup, 3)) if sup > 0 and net > 0 else None, "cout_ha": f(q(cout / sup, self.ent.devise)) if sup > 0 and cout > 0 else None,
                "cout_unitaire": f(round(cout / net, 4)) if net > 0 and cout > 0 else None}

    def estimation(self, c: Culture) -> dict | None:
        """Rendement attendu : moyenne de vos cultures précédentes du même nom, sinon le rendement prévu que vous avez saisi."""
        sup = d(c.superficie_ha)
        if sup <= 0:
            return None
        autres = self.db.execute(select(Culture).where(Culture.entreprise_id == self.eid, Culture.id != c.id, func.lower(Culture.nom) == c.nom.strip().lower(), Culture.superficie_ha > 0)).scalars().all()
        t = self._totaux([a.id for a in autres]) if autres else {}
        rendements = [(d(x.get("brute", 0)) - d(x.get("pertes", 0))) / d(a.superficie_ha) for a in autres if (x := t.get(a.id)) and d(x.get("brute", 0)) - d(x.get("pertes", 0)) > 0]
        if rendements:
            r, source = sum(rendements, Decimal(0)) / len(rendements), "historique"
        elif c.rendement_prevu_ha:
            r, source = d(c.rendement_prevu_ha), "saisie"
        else:
            return None
        return {"source": source, "rendement_ha": f(round(r, 3)), "production_estimee": f(round(r * sup, 3)), "nb_references": len(rendements)}

    # ------------------------------------------------------------------ lecture
    def _noms(self) -> dict:
        parcelles = {p.id: p for p in self.db.execute(select(Parcelle).where(Parcelle.entreprise_id == self.eid)).scalars()}
        expl = {e.id: e.nom for e in self.db.execute(select(Exploitation).where(Exploitation.entreprise_id == self.eid)).scalars()}
        saisons = {s.id: s.nom for s in self.db.execute(select(SaisonAgricole).where(SaisonAgricole.entreprise_id == self.eid)).scalars()}
        return {"parcelles": parcelles, "exploitations": expl, "saisons": saisons}

    def _culture_resume(self, c: Culture, noms: dict, totaux: dict) -> dict:
        p = noms["parcelles"].get(c.parcelle_id)
        b = self.bilan(c, totaux.get(c.id, {}))
        return {"id": c.id, "nom": c.nom, "variete": c.variete, "statut": c.statut, "parcelle_id": c.parcelle_id, "parcelle": p.nom if p else None,
                "exploitation": noms["exploitations"].get(p.exploitation_id) if p else None, "saison_id": c.saison_id, "saison": noms["saisons"].get(c.saison_id),
                "produit_id": c.produit_id, "superficie_ha": f(c.superficie_ha), "date_semis": c.date_semis, "date_recolte_prevue": c.date_recolte_prevue,
                "cout_total": b["cout_total"], "recolte_nette": b["recolte_nette"], "rendement_ha": b["rendement_ha"]}

    def lister_cultures(self, parcelle_id: int | None = None, saison_id: int | None = None, statut: str | None = None) -> list[dict]:
        cond = [Culture.entreprise_id == self.eid]
        if parcelle_id:
            cond.append(Culture.parcelle_id == parcelle_id)
        if saison_id:
            cond.append(Culture.saison_id == saison_id)
        if statut == "actives":
            cond.append(Culture.statut.in_(("planifiee", "en_cours")))
        elif statut:
            cond.append(Culture.statut == statut)
        cultures = self.db.execute(select(Culture).where(*cond).order_by(Culture.id.desc()).limit(300)).scalars().all()
        noms, totaux = self._noms(), self._totaux([c.id for c in cultures])
        return [self._culture_resume(c, noms, totaux) for c in cultures]

    def detail_culture(self, culture_id: int) -> dict | None:
        c = self.get(Culture, culture_id)
        if c is None:
            return None
        noms = self._noms()
        totaux = self._totaux([c.id])
        produits = {p.id: p for p in self.db.execute(select(Produit).where(Produit.entreprise_id == self.eid, Produit.id.in_(
            [x for x in [c.produit_id] + [o.produit_id for o in self.db.execute(select(OperationAgricole).where(OperationAgricole.culture_id == c.id)).scalars()] if x]))).scalars()}
        ops = self.db.execute(select(OperationAgricole).where(OperationAgricole.culture_id == c.id, OperationAgricole.entreprise_id == self.eid)
                              .order_by(OperationAgricole.date_operation.desc(), OperationAgricole.id.desc())).scalars().all()
        recoltes = self.db.execute(select(Recolte).where(Recolte.culture_id == c.id, Recolte.entreprise_id == self.eid).order_by(Recolte.date_recolte.desc(), Recolte.id.desc())).scalars().all()
        return {**self._culture_resume(c, noms, totaux), "notes": c.notes, "rendement_prevu_ha": f(c.rendement_prevu_ha),
                "produit": produits[c.produit_id].nom if c.produit_id in produits else None, "bilan": self.bilan(c, totaux.get(c.id, {})), "estimation": self.estimation(c),
                "operations": [{"id": o.id, "type_operation": o.type_operation, "date": o.date_operation, "description": o.description,
                                "produit": produits[o.produit_id].nom if o.produit_id in produits else None, "quantite": f(o.quantite),
                                "cout_intrants": f(o.cout_intrants), "cout_autres": f(o.cout_autres), "cout": f(d(o.cout_intrants) + d(o.cout_autres))} for o in ops],
                "recoltes": [{"id": r.id, "lot": r.lot, "date": r.date_recolte, "quantite": f(r.quantite), "perte": f(r.perte), "net": f(d(r.quantite) - d(r.perte)),
                              "unite": r.unite, "qualite": r.qualite, "stocke": r.stocke} for r in recoltes]}

    def classement_parcelles(self, saison_id: int | None = None) -> list[dict]:
        noms = self._noms()
        cond = [Culture.entreprise_id == self.eid] + ([Culture.saison_id == saison_id] if saison_id else [])
        cultures = self.db.execute(select(Culture).where(*cond)).scalars().all()
        totaux = self._totaux([c.id for c in cultures]) if cultures else {}
        par_parcelle: dict[int, dict] = {}
        for c in cultures:
            t = totaux.get(c.id, {})
            net = d(t.get("brute", 0)) - d(t.get("pertes", 0))
            a = par_parcelle.setdefault(c.parcelle_id, {"net": Decimal(0), "sup_recoltee": Decimal(0), "cout": Decimal(0), "sup": Decimal(0), "nb": 0})
            a["cout"] += d(t.get("intrants", 0)) + d(t.get("autres", 0))
            a["sup"] += d(c.superficie_ha)
            a["nb"] += 1
            if net > 0:
                a["net"] += net
                a["sup_recoltee"] += d(c.superficie_ha)
        lignes = []
        for pid, a in par_parcelle.items():
            p = noms["parcelles"].get(pid)
            if p is None or not p.is_active:
                continue
            lignes.append({"parcelle_id": pid, "parcelle": p.nom, "exploitation": noms["exploitations"].get(p.exploitation_id), "superficie_ha": f(p.superficie_ha), "nb_cultures": a["nb"],
                           "production_nette": f(a["net"]), "rendement_ha": f(round(a["net"] / a["sup_recoltee"], 3)) if a["sup_recoltee"] > 0 else None,
                           "cout_total": f(q(a["cout"], self.ent.devise)), "cout_ha": f(q(a["cout"] / a["sup"], self.ent.devise)) if a["sup"] > 0 and a["cout"] > 0 else None})
        lignes.sort(key=lambda x: (x["rendement_ha"] is None, -(x["rendement_ha"] or 0), x["parcelle"]))
        return lignes

    def apercu(self, saison_id: int | None = None) -> dict:
        nb = lambda m, *c: self.db.execute(select(func.count()).select_from(m).where(m.entreprise_id == self.eid, *c)).scalar_one()
        parcelles = self.db.execute(select(func.count(), func.coalesce(func.sum(Parcelle.superficie_ha), 0)).where(Parcelle.entreprise_id == self.eid, Parcelle.is_active.is_(True))).one()
        actives = self.db.execute(select(func.count(), func.coalesce(func.sum(Culture.superficie_ha), 0)).where(Culture.entreprise_id == self.eid, Culture.statut == "en_cours")).one()
        cond_c = [Culture.entreprise_id == self.eid] + ([Culture.saison_id == saison_id] if saison_id else [])
        ids = [c.id for c in self.db.execute(select(Culture.id).where(*cond_c)).all()] if saison_id else None
        totaux = self._totaux(ids)
        cout = sum((d(x.get("intrants", 0)) + d(x.get("autres", 0)) for x in totaux.values()), Decimal(0))
        prod = sum((d(x.get("brute", 0)) - d(x.get("pertes", 0)) for x in totaux.values()), Decimal(0))
        return {"saison_id": saison_id, "exploitations": nb(Exploitation, Exploitation.is_active.is_(True)), "parcelles": parcelles[0], "superficie_ha": f(parcelles[1]),
                "cultures_en_cours": actives[0], "superficie_en_culture_ha": f(actives[1]), "cout_total": f(q(cout, self.ent.devise)), "production_nette": f(prod),
                "classement": self.classement_parcelles(saison_id)}

    def tracabilite(self, lot: str) -> dict | None:
        r = self.db.execute(select(Recolte).where(Recolte.entreprise_id == self.eid, Recolte.lot == lot)).scalar_one_or_none()
        if r is None:
            return None
        c = self.db.get(Culture, r.culture_id)
        noms = self._noms()
        p = noms["parcelles"].get(c.parcelle_id)
        ops = self.db.execute(select(OperationAgricole).where(OperationAgricole.culture_id == c.id, OperationAgricole.entreprise_id == self.eid,
                                                              OperationAgricole.date_operation <= r.date_recolte).order_by(OperationAgricole.date_operation, OperationAgricole.id)).scalars().all()
        produits = {x.id: x.nom for x in self.db.execute(select(Produit).where(Produit.entreprise_id == self.eid, Produit.id.in_([o.produit_id for o in ops if o.produit_id] or [0]))).scalars()}
        intrants: dict[str, Decimal] = {}
        for o in ops:
            if o.produit_id and o.quantite:
                intrants[produits.get(o.produit_id, "?")] = intrants.get(produits.get(o.produit_id, "?"), Decimal(0)) + d(o.quantite)
        return {"lot": r.lot, "date_recolte": r.date_recolte, "quantite": f(r.quantite), "perte": f(r.perte), "net": f(d(r.quantite) - d(r.perte)), "unite": r.unite, "qualite": r.qualite, "stocke": r.stocke,
                "culture": {"id": c.id, "nom": c.nom, "variete": c.variete, "date_semis": c.date_semis}, "saison": noms["saisons"].get(c.saison_id),
                "parcelle": {"id": p.id, "nom": p.nom, "superficie_ha": f(p.superficie_ha), "type_sol": p.type_sol} if p else None,
                "exploitation": noms["exploitations"].get(p.exploitation_id) if p else None,
                "operations": [{"type_operation": o.type_operation, "date": o.date_operation, "description": o.description, "produit": produits.get(o.produit_id), "quantite": f(o.quantite)} for o in ops],
                "intrants": [{"produit": k, "quantite": f(v)} for k, v in intrants.items()]}
