"""Tableau de bord : tout est calculé en devise de l'entreprise avec le taux figé sur chaque pièce."""
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from core.dependencies import Ctx
from core.money import q
from core.temps import aujourdhui
from models.depense import Depense
from models.piece import Encaissement, LignePiece, Piece, StatutPiece, TypePiece
from models.produit import Produit
from services.produit_service import ProduitService

VALIDES = (StatutPiece.EMIS, StatutPiece.PARTIEL, StatutPiece.PAYE)


def _debut_mois(j: date, decalage: int = 0) -> date:
    m = j.month - 1 - decalage
    return date(j.year + m // 12, m % 12 + 1, 1)


class DashboardService:
    def __init__(self, ctx: Ctx):
        self.ctx, self.db, self.ent = ctx, ctx.db, ctx.entreprise
        self.devise = ctx.entreprise.devise

    def _ca_pieces(self, du: date, au: date, avec_lignes: bool = False) -> list[Piece]:
        q_ = select(Piece).where(Piece.entreprise_id == self.ent.id, Piece.type_piece.in_((TypePiece.FACTURE, TypePiece.AVOIR)),
                                 Piece.statut.in_(VALIDES), Piece.date_emission >= du, Piece.date_emission <= au)
        if avec_lignes:
            q_ = q_.options(selectinload(Piece.lignes))
        return list(self.db.execute(q_).scalars())

    @staticmethod
    def _signe(p: Piece) -> Decimal:
        return Decimal(-1) if p.type_piece == TypePiece.AVOIR else Decimal(1)

    def _ca(self, pieces: list[Piece]) -> Decimal:
        return sum((self._signe(p) * Decimal(p.sous_total) * Decimal(p.taux_change) for p in pieces), Decimal(0))

    def _encaisse(self, du: date, au: date) -> Decimal:
        lignes = self.db.execute(select(Encaissement.montant, Piece.taux_change).join(Piece, Piece.id == Encaissement.piece_id).where(
            Encaissement.entreprise_id == self.ent.id, Encaissement.annule.is_(False), Encaissement.avoir_piece_id.is_(None),
            Encaissement.date_paiement >= du, Encaissement.date_paiement <= au)).all()
        return sum((Decimal(m) * Decimal(t) for m, t in lignes), Decimal(0))

    def _depenses(self, du: date, au: date) -> Decimal:
        lignes = self.db.execute(select(Depense.montant_ht, Depense.taux_change).where(Depense.entreprise_id == self.ent.id, Depense.date_depense >= du, Depense.date_depense <= au)).all()
        return sum((Decimal(m) * Decimal(t) for m, t in lignes), Decimal(0))

    def chiffres(self, du: date, au: date) -> dict[str, Decimal]:
        """CA HT, encaissements et dépenses HT sur une période (devise de l'entreprise)."""
        return {"ca": self._ca(self._ca_pieces(du, au)), "encaisse": self._encaisse(du, au), "depenses": self._depenses(du, au)}

    def resume(self) -> dict:
        aujourd = aujourdhui(self.ent.fuseau)
        debut, debut_prec = _debut_mois(aujourd), _debut_mois(aujourd, 1)
        fin_prec = debut - timedelta(days=1)
        q2 = lambda v: float(q(v, self.devise))

        ca_mois_p = self._ca_pieces(debut, aujourd, avec_lignes=True)
        ca_mois, ca_prec = self._ca(ca_mois_p), self._ca(self._ca_pieces(debut_prec, fin_prec))
        encaisse, encaisse_prec = self._encaisse(debut, aujourd), self._encaisse(debut_prec, fin_prec)
        dep, dep_prec = self._depenses(debut, aujourd), self._depenses(debut_prec, fin_prec)

        # Marge brute (lignes dont le coût est connu uniquement : on n'invente pas de marge)
        marge, base = Decimal(0), Decimal(0)
        for p in ca_mois_p:
            if p.type_piece != TypePiece.FACTURE:
                continue
            for l in p.lignes:
                if Decimal(l.cout_unitaire) > 0:
                    ht = Decimal(l.total_ht) * Decimal(p.taux_change)
                    marge += ht - Decimal(l.quantite) * Decimal(l.cout_unitaire)
                    base += ht

        # Créances et âge des impayés
        ouvertes = list(self.db.execute(select(Piece).where(Piece.entreprise_id == self.ent.id, Piece.type_piece == TypePiece.FACTURE,
                                                            Piece.statut.in_((StatutPiece.EMIS, StatutPiece.PARTIEL)))).scalars())
        seaux = {"non_echu": Decimal(0), "j1_30": Decimal(0), "j31_60": Decimal(0), "j61_90": Decimal(0), "j90_plus": Decimal(0)}
        creances = retard = Decimal(0)
        nb_retard = 0
        for p in ouvertes:
            reste = p.solde * Decimal(p.taux_change)
            creances += reste
            jours = (aujourd - p.date_echeance).days if p.date_echeance else -1
            if jours <= 0:
                seaux["non_echu"] += reste
            else:
                retard += reste
                nb_retard += 1
                seaux["j1_30" if jours <= 30 else "j31_60" if jours <= 60 else "j61_90" if jours <= 90 else "j90_plus"] += reste

        # 30 derniers jours : série quotidienne, top produits, top clients
        d30 = aujourd - timedelta(days=29)
        p30 = self._ca_pieces(d30, aujourd, avec_lignes=True)
        par_jour: dict[date, Decimal] = defaultdict(Decimal)
        par_produit: dict[str, Decimal] = defaultdict(Decimal)
        par_client: dict[str, Decimal] = defaultdict(Decimal)
        for p in p30:
            sgn = self._signe(p)
            par_jour[p.date_emission] += sgn * Decimal(p.sous_total) * Decimal(p.taux_change)
            if p.type_piece == TypePiece.FACTURE:
                par_client[p.client_nom or "—"] += Decimal(p.sous_total) * Decimal(p.taux_change)
                for l in p.lignes:
                    par_produit[l.designation] += Decimal(l.total_ht) * Decimal(p.taux_change)
        serie_30 = [{"date": (d30 + timedelta(days=i)).isoformat(), "ca": q2(par_jour.get(d30 + timedelta(days=i), 0))} for i in range(30)]
        top = lambda dico: [{"nom": k, "montant": q2(v)} for k, v in sorted(dico.items(), key=lambda kv: kv[1], reverse=True)[:5]]

        # 6 mois : CA vs dépenses
        mensuel = []
        for i in range(5, -1, -1):
            a, b = _debut_mois(aujourd, i), (_debut_mois(aujourd, i - 1) - timedelta(days=1)) if i > 0 else aujourd
            mensuel.append({"mois": a.strftime("%Y-%m"), "ca": q2(self._ca(self._ca_pieces(a, b))), "depenses": q2(self._depenses(a, b))})

        produits = ProduitService(self.db, self.ent.id)
        valeur_stock = sum((Decimal(p.stock) * Decimal(p.prix_achat) for p in self.db.execute(select(Produit).where(
            Produit.entreprise_id == self.ent.id, Produit.is_active.is_(True), Produit.suivi_stock.is_(True), Produit.stock > 0)).scalars()), Decimal(0))
        alertes = produits.alertes_stock(8)
        devis_attente = self.db.execute(select(Piece.id).where(Piece.entreprise_id == self.ent.id, Piece.type_piece == TypePiece.DEVIS, Piece.statut == StatutPiece.EMIS)).all()
        brouillons = self.db.execute(select(Piece.id).where(Piece.entreprise_id == self.ent.id, Piece.statut == StatutPiece.BROUILLON)).all()

        def evolution(actuel: Decimal, prec: Decimal):
            return None if prec == 0 else round(float((actuel - prec) / abs(prec) * 100), 1)

        return {
            "devise": self.devise,
            "periode": {"debut": debut.isoformat(), "fin": aujourd.isoformat()},
            "ca": {"mois": q2(ca_mois), "precedent": q2(ca_prec), "evolution": evolution(ca_mois, ca_prec)},
            "encaisse": {"mois": q2(encaisse), "precedent": q2(encaisse_prec), "evolution": evolution(encaisse, encaisse_prec)},
            "depenses": {"mois": q2(dep), "precedent": q2(dep_prec), "evolution": evolution(dep, dep_prec)},
            "resultat": {"mois": q2(ca_mois - dep), "note": "CA HT − dépenses HT (indicatif, hors comptabilité)"},
            "marge": {"montant": q2(marge), "pct": round(float(marge / base * 100), 1) if base else None},
            "creances": {"total": q2(creances), "en_retard": q2(retard), "nb_en_retard": nb_retard, "age": {k: q2(v) for k, v in seaux.items()}},
            "stock": {"valeur": q2(valeur_stock), "nb_alertes": len(alertes), "alertes": [{"id": p.id, "nom": p.nom, "stock": float(p.stock), "seuil": float(p.seuil_alerte), "unite": p.unite} for p in alertes]},
            "serie_30j": serie_30,
            "serie_mensuelle": mensuel,
            "top_produits": top(par_produit),
            "top_clients": top(par_client),
            "a_faire": {"factures_en_retard": nb_retard, "devis_en_attente": len(devis_attente), "brouillons": len(brouillons), "stock_bas": len(alertes)},
        }
