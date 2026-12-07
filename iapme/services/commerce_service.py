"""Module Commerce et distribution : ventes par point de vente, transferts entre entrepôts, prévision de réapprovisionnement."""
import math
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import func, select

from core.dependencies import Ctx
from core.exceptions import ErreurMetier
from core.money import d, q, q_qte
from core.temps import aujourdhui
from models.piece import LignePiece, Piece, StatutPiece, TypePiece
from models.produit import Produit, Typeproduit
from models.site import Entrepot, Etablissement, StockEntrepot, TransfertStock
from services.site_service import EntrepotService
from services.stock_service import StockService

STATUTS_VALIDES = (StatutPiece.EMIS, StatutPiece.PARTIEL, StatutPiece.PAYE)
ORDRE_NIVEAU = {"rupture": 0, "critique": 1, "bientot": 2, "bas": 3}


class CommerceService:
    def __init__(self, ctx: Ctx):
        self.ctx, self.db, self.ent = ctx, ctx.db, ctx.entreprise
        self.stock = StockService(ctx.db, ctx.entreprise)
        self.sites = EntrepotService(ctx.db, ctx.entreprise.id, ctx.entreprise.langue)

    # ------------------------------------------------------------------ ventes par point de vente
    def ventes_par_site(self, jours: int = 30) -> dict:
        fin = aujourdhui(self.ent.fuseau)
        debut = fin - timedelta(days=jours - 1)
        principal = self.sites.principal()
        entrepots = {e.id: e for e in self.db.execute(select(Entrepot).where(Entrepot.entreprise_id == self.ent.id)).scalars()}
        etabs = {e.id: e.nom for e in self.db.execute(select(Etablissement).where(Etablissement.entreprise_id == self.ent.id)).scalars()}
        agreg: dict[int, dict] = {}
        pieces = self.db.execute(select(Piece).where(Piece.entreprise_id == self.ent.id, Piece.type_piece.in_((TypePiece.FACTURE, TypePiece.AVOIR)),
                                                     Piece.statut.in_(STATUTS_VALIDES), Piece.date_emission >= debut, Piece.date_emission <= fin)).scalars()
        for p in pieces:
            cle = p.entrepot_id or principal.id
            a = agreg.setdefault(cle, {"ca_ht": Decimal(0), "nb_factures": 0})
            signe = 1 if p.type_piece == TypePiece.FACTURE else -1
            a["ca_ht"] += signe * d(p.sous_total) * d(p.taux_change)
            a["nb_factures"] += 1 if signe > 0 else 0
        total = sum((a["ca_ht"] for a in agreg.values()), Decimal(0))
        lignes = []
        for eid, a in agreg.items():
            e = entrepots.get(eid)
            lignes.append({"entrepot_id": eid, "nom": e.nom if e else "—", "etablissement": etabs.get(e.etablissement_id) if e else None, "principal": bool(e and e.principal),
                           "ca_ht": float(q(a["ca_ht"], self.ent.devise)), "nb_factures": a["nb_factures"],
                           "part_pct": float(round(a["ca_ht"] / total * 100, 1)) if total > 0 else 0.0})
        lignes.sort(key=lambda x: -x["ca_ht"])
        return {"du": debut, "au": fin, "jours": jours, "total_ht": float(q(total, self.ent.devise)), "sites": lignes}

    # ------------------------------------------------------------------ transferts
    def transferer(self, produit_id: int, depuis_id: int, vers_id: int, quantite: Decimal, note: str | None) -> TransfertStock:
        if depuis_id == vers_id:
            raise ErreurMetier("Choisissez deux entrepôts différents.")
        p = self.db.execute(select(Produit).where(Produit.id == produit_id, Produit.entreprise_id == self.ent.id, Produit.is_active.is_(True))).scalar_one_or_none()
        if p is None:
            raise ErreurMetier("Produit introuvable.")
        if p.type_produit == Typeproduit.SERVICE or not p.suivi_stock:
            raise ErreurMetier("Ce produit n'a pas de stock à transférer.")
        dep, ver = self.stock.entrepot(depuis_id), self.stock.entrepot(vers_id)
        qte = q_qte(quantite)
        dispo = self.stock.disponible(p, dep)
        if dispo < qte and not self.ent.stock_negatif:
            raise ErreurMetier(f"Stock insuffisant dans « {dep.nom} » (disponible : {dispo}).")
        if not dep.principal:
            ligne = self.stock._ligne(p, dep)
            ligne.quantite = q_qte(d(ligne.quantite) - qte)
        if not ver.principal:
            ligne = self.stock._ligne(p, ver)
            ligne.quantite = q_qte(d(ligne.quantite) + qte)
        t = TransfertStock(entreprise_id=self.ent.id, produit_id=p.id, depuis_entrepot_id=dep.id, vers_entrepot_id=ver.id, quantite=qte, note=note, utilisateur_id=self.ctx.user.id)
        self.db.add(t)
        self.db.flush()
        self.ctx.journaliser("stock.transfert", "produit", p.id, f"{qte} {p.unite or ''} {dep.nom} → {ver.nom}".replace("  ", " "))
        self.db.commit()
        return t

    def lister_transferts(self, limite: int = 50) -> list[dict]:
        self.sites.principal()
        noms = {e.id: e.nom for e in self.db.execute(select(Entrepot).where(Entrepot.entreprise_id == self.ent.id)).scalars()}
        lignes = self.db.execute(select(TransfertStock, Produit.nom, Produit.unite).join(Produit, Produit.id == TransfertStock.produit_id)
                                 .where(TransfertStock.entreprise_id == self.ent.id).order_by(TransfertStock.id.desc()).limit(limite)).all()
        return [{"id": t.id, "produit_id": t.produit_id, "produit": nom, "unite": unite, "quantite": float(t.quantite), "depuis": noms.get(t.depuis_entrepot_id),
                 "vers": noms.get(t.vers_entrepot_id), "note": t.note, "date": t.created_at} for t, nom, unite in lignes]

    # ------------------------------------------------------------------ prévision d'approvisionnement
    def reappro(self, fenetre: int = 60, couverture: int = 30) -> dict:
        """Vitesse de vente moyenne sur `fenetre` jours → jours de stock restants → quantité à commander pour couvrir `couverture` jours."""
        fin = aujourdhui(self.ent.fuseau)
        debut = fin - timedelta(days=fenetre - 1)
        vendu: dict[int, Decimal] = {}
        rows = self.db.execute(select(LignePiece.produit_id, Piece.type_piece, func.sum(LignePiece.quantite)).join(Piece, Piece.id == LignePiece.piece_id)
                               .where(Piece.entreprise_id == self.ent.id, Piece.type_piece.in_((TypePiece.FACTURE, TypePiece.AVOIR)), Piece.statut.in_(STATUTS_VALIDES),
                                      Piece.date_emission >= debut, Piece.date_emission <= fin, LignePiece.produit_id.is_not(None))
                               .group_by(LignePiece.produit_id, Piece.type_piece)).all()
        for pid, type_piece, qte in rows:
            vendu[pid] = vendu.get(pid, Decimal(0)) + (d(qte) if type_piece == TypePiece.FACTURE else -d(qte))
        produits = self.db.execute(select(Produit).where(Produit.entreprise_id == self.ent.id, Produit.is_active.is_(True), Produit.suivi_stock.is_(True),
                                                          Produit.type_produit == Typeproduit.PRODUIT)).scalars().all()
        items = []
        for p in produits:
            stock, seuil = d(p.stock), d(p.seuil_alerte)
            v = max(vendu.get(p.id, Decimal(0)), Decimal(0))
            vitesse = v / fenetre
            jours = float(round(stock / vitesse, 1)) if vitesse > 0 and stock > 0 else (0.0 if vitesse > 0 else None)
            if stock <= 0 and (vitesse > 0 or seuil > 0):
                niveau = "rupture"
            elif jours is not None and jours <= 7:
                niveau = "critique"
            elif jours is not None and jours <= 14:
                niveau = "bientot"
            elif seuil > 0 and stock <= seuil:
                niveau = "bas"
            else:
                continue
            suggere = max(Decimal(0), Decimal(math.ceil(vitesse * couverture + seuil - stock))) if (vitesse > 0 or seuil > 0) else Decimal(0)
            items.append({"produit_id": p.id, "nom": p.nom, "unite": p.unite, "stock": float(stock), "seuil_alerte": float(seuil), "vendu": float(v),
                          "vitesse_jour": float(round(vitesse, 3)), "jours_restants": jours, "quantite_suggeree": float(suggere), "prix_achat": float(d(p.prix_achat)), "niveau": niveau})
        items.sort(key=lambda x: (ORDRE_NIVEAU[x["niveau"]], x["jours_restants"] if x["jours_restants"] is not None else 9e9, x["nom"]))
        return {"fenetre_jours": fenetre, "couverture_jours": couverture, "items": items}

    def apercu(self) -> dict:
        ventes = self.ventes_par_site(30)
        nb_ent = self.db.execute(select(func.count()).select_from(Entrepot).where(Entrepot.entreprise_id == self.ent.id, Entrepot.is_active.is_(True))).scalar_one()
        reappro = self.reappro()["items"]
        return {"ventes_par_site": ventes, "nb_entrepots": nb_ent, "a_reapprovisionner": len(reappro),
                "en_rupture": sum(1 for i in reappro if i["niveau"] == "rupture"), "transferts_recents": len(self.lister_transferts(10))}
