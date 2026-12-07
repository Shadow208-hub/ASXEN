"""Commandes clients (→ facture) et fournisseurs (→ réception en stock). Les totaux sont toujours recalculés côté serveur
avec les mêmes règles que les pièces (remises, TVA, devise)."""
from datetime import date
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from core.dependencies import Ctx
from core.exceptions import ErreurMetier
from core.money import d, q
from core.temps import aujourdhui
from models.clients import Client, Fournisseur
from models.commande import Commande, LigneCommande
from models.piece import TypePiece
from models.produit import Produit
from models.stock import MotifStock
from schemas.commande import CommandeIn, CommandeUpdate, FacturationIn, ReceptionIn
from schemas.piece import LigneIn, PieceIn
from services.numerotation import prochain_code
from services.piece_service import PieceError, PieceService

PREFIXES = {"client": "CMD", "fournisseur": "ACH"}
OUVERTES = ("confirmee", "partielle")


class CommandeService:
    def __init__(self, ctx: Ctx):
        self.ctx, self.db, self.ent = ctx, ctx.db, ctx.entreprise
        self.pieces = PieceService(ctx)

    # ------------------------------------------------------------------ lecture
    def _requete(self):
        return select(Commande).where(Commande.entreprise_id == self.ent.id).options(selectinload(Commande.lignes))

    def get(self, commande_id: int) -> Commande | None:
        return self.db.execute(self._requete().where(Commande.id == commande_id)).scalar_one_or_none()

    def lister(self, sens: str | None = None, statut: str | None = None, q_texte: str | None = None, limite: int = 50, decalage: int = 0) -> tuple[list[Commande], int]:
        cond = [Commande.entreprise_id == self.ent.id]
        if sens:
            cond.append(Commande.sens == sens)
        if statut == "ouvertes":
            cond.append(Commande.statut.in_(OUVERTES))
        elif statut:
            cond.append(Commande.statut == statut)
        if q_texte:
            motif = f"%{q_texte.strip()}%"
            cond.append(or_(Commande.numero.ilike(motif), Commande.tiers_nom.ilike(motif)))
        total = self.db.execute(select(func.count()).select_from(Commande).where(*cond)).scalar_one()
        lignes = self.db.execute(select(Commande).where(*cond).options(selectinload(Commande.lignes)).order_by(Commande.date_commande.desc(), Commande.id.desc())
                                 .limit(limite).offset(decalage)).scalars().all()
        return list(lignes), total

    # ------------------------------------------------------------------ calculs
    def _tiers(self, sens: str, client_id: int | None, fournisseur_id: int | None, nom: str | None) -> tuple[int | None, int | None, str | None]:
        if sens == "client":
            if client_id is None:
                return None, None, nom or None
            c = self.db.execute(select(Client).where(Client.id == client_id, Client.entreprise_id == self.ent.id)).scalar_one_or_none()
            if c is None:
                raise ErreurMetier("Client introuvable.")
            return c.id, None, c.nom
        if fournisseur_id is None:
            return None, None, nom or None
        f = self.db.execute(select(Fournisseur).where(Fournisseur.id == fournisseur_id, Fournisseur.entreprise_id == self.ent.id)).scalar_one_or_none()
        if f is None:
            raise ErreurMetier("Fournisseur introuvable.")
        return None, f.id, f.nom

    def _lignes(self, sens: str, lignes_in: list[LigneIn], devise: str) -> tuple[list[LigneCommande], Decimal, Decimal, Decimal]:
        """Chez un fournisseur, le prix par défaut est le prix d'achat du produit (converti dans la devise de la commande)."""
        if sens == "fournisseur":
            ids = [l.produit_id for l in lignes_in if l.produit_id and l.prix_unitaire is None]
            if ids:
                achats = {p.id: p for p in self.db.execute(select(Produit).where(Produit.entreprise_id == self.ent.id, Produit.id.in_(ids))).scalars()}
                completees = []
                for l in lignes_in:
                    if l.produit_id in achats and l.prix_unitaire is None:
                        pa = d(achats[l.produit_id].prix_achat)
                        pa = self.pieces.fx.convertir(pa, self.ent.devise, devise) if devise != self.ent.devise else pa
                        l = l.model_copy(update={"prix_unitaire": pa})
                    completees.append(l)
                lignes_in = completees
        try:
            calculees, ht, tva, total = self.pieces._calculer(lignes_in, devise)
        except PieceError as exc:
            raise ErreurMetier(str(exc)) from exc
        lignes = [LigneCommande(produit_id=l.produit_id, position=l.position, designation=l.designation, quantite=l.quantite, unite=l.unite, prix_unitaire=l.prix_unitaire,
                                remise_pct=l.remise_pct, tva_taux=l.tva_taux, total_ht=l.total_ht, total_tva=l.total_tva, total_ttc=l.total_ttc) for l in calculees]
        return lignes, ht, tva, total

    def _devise(self, devise: str | None) -> tuple[str, Decimal]:
        try:
            return self.pieces._devise(devise)
        except PieceError as exc:
            raise ErreurMetier(str(exc)) from exc

    # ------------------------------------------------------------------ création / modification
    def creer(self, data: CommandeIn) -> Commande:
        devise, taux = self._devise(data.devise)
        client_id, fournisseur_id, nom = self._tiers(data.sens, data.client_id, data.fournisseur_id, data.tiers_nom)
        if data.entrepot_id is not None:
            self.pieces.stock.entrepot(data.entrepot_id)
        lignes, ht, tva, total = self._lignes(data.sens, data.lignes, devise)
        jour = data.date_commande or aujourdhui(self.ent.fuseau)
        numero = prochain_code(self.db, self.ent.id, f"commande-{data.sens}", PREFIXES[data.sens], jour)
        c = Commande(entreprise_id=self.ent.id, sens=data.sens, numero=numero, statut="confirmee" if data.confirmer else "brouillon", client_id=client_id,
                     fournisseur_id=fournisseur_id, tiers_nom=nom, devise=devise, taux_change=taux, sous_total=ht, total_tva=tva, total=total, date_commande=jour,
                     date_prevue=data.date_prevue, entrepot_id=data.entrepot_id, notes=data.notes, cree_par=self.ctx.user.id, lignes=lignes)
        self.db.add(c)
        self.db.flush()
        self.ctx.journaliser(f"commande.{data.sens}.creee", "commande", c.id, numero)
        self.db.commit()
        return self.get(c.id)

    def modifier(self, commande_id: int, data: CommandeUpdate) -> Commande | None:
        c = self.get(commande_id)
        if c is None:
            return None
        if c.statut != "brouillon":
            raise ErreurMetier("Seule une commande en brouillon peut être modifiée.")
        champs = data.model_dump(exclude_unset=True)
        if "devise" in champs and champs["devise"]:
            c.devise, c.taux_change = self._devise(champs["devise"])
        if {"client_id", "fournisseur_id", "tiers_nom"} & set(champs):
            c.client_id, c.fournisseur_id, c.tiers_nom = self._tiers(c.sens, champs.get("client_id", c.client_id), champs.get("fournisseur_id", c.fournisseur_id),
                                                                    champs.get("tiers_nom", c.tiers_nom))
        if "entrepot_id" in champs:
            if champs["entrepot_id"] is not None:
                self.pieces.stock.entrepot(champs["entrepot_id"])
            c.entrepot_id = champs["entrepot_id"]
        for k in ("date_commande", "date_prevue", "notes"):
            if k in champs:
                setattr(c, k, champs[k])
        if data.lignes is not None or "devise" in champs:
            lignes_in = data.lignes if data.lignes is not None else [
                LigneIn(produit_id=l.produit_id, designation=l.designation, quantite=l.quantite, unite=l.unite, prix_unitaire=l.prix_unitaire, remise_pct=l.remise_pct, tva_taux=l.tva_taux)
                for l in c.lignes]
            nouvelles, ht, tva, total = self._lignes(c.sens, lignes_in, c.devise)
            for l in list(c.lignes):
                self.db.delete(l)
            self.db.flush()
            c.lignes, c.sous_total, c.total_tva, c.total = nouvelles, ht, tva, total
        self.ctx.journaliser("commande.modifiee", "commande", c.id, c.numero)
        self.db.commit()
        return self.get(c.id)

    def supprimer_brouillon(self, commande_id: int) -> bool:
        c = self.get(commande_id)
        if c is None:
            return False
        if c.statut != "brouillon":
            raise ErreurMetier("Seuls les brouillons peuvent être supprimés ; annulez la commande sinon.")
        self.db.delete(c)
        self.ctx.journaliser("commande.supprimee", "commande", commande_id, c.numero)
        self.db.commit()
        return True

    # ------------------------------------------------------------------ workflow
    def confirmer(self, commande_id: int) -> Commande | None:
        c = self.get(commande_id)
        if c is None:
            return None
        if c.statut != "brouillon":
            raise ErreurMetier("Cette commande est déjà confirmée.")
        c.statut = "confirmee"
        self.ctx.journaliser("commande.confirmee", "commande", c.id, c.numero)
        self.db.commit()
        return self.get(c.id)

    def annuler(self, commande_id: int) -> Commande | None:
        c = self.get(commande_id)
        if c is None:
            return None
        if c.statut in ("terminee", "annulee"):
            raise ErreurMetier("Cette commande est déjà " + ("terminée." if c.statut == "terminee" else "annulée."))
        if any(Decimal(l.quantite_traitee) > 0 for l in c.lignes):
            raise ErreurMetier("Des quantités ont déjà été reçues : la commande ne peut plus être annulée.")
        c.statut = "annulee"
        self.ctx.journaliser("commande.annulee", "commande", c.id, c.numero)
        self.db.commit()
        return self.get(c.id)

    def recevoir(self, commande_id: int, data: ReceptionIn) -> Commande | None:
        """Réception (totale ou partielle) d'une commande fournisseur : le stock augmente et le prix d'achat peut être mis à jour."""
        c = self.get(commande_id)
        if c is None:
            return None
        if c.sens != "fournisseur":
            raise ErreurMetier("Seule une commande fournisseur peut être réceptionnée.")
        if c.statut not in OUVERTES:
            raise ErreurMetier("Confirmez la commande avant de réceptionner." if c.statut == "brouillon" else "Cette commande n'est plus ouverte.")
        entrepot_id = data.entrepot_id or c.entrepot_id
        par_id = {l.id: l for l in c.lignes}
        demandes = {r.ligne_id: d(r.quantite) for r in data.lignes} if data.lignes else {l.id: d(l.quantite) - d(l.quantite_traitee) for l in c.lignes}
        recu = 0
        for ligne_id, qte in demandes.items():
            l = par_id.get(ligne_id)
            if l is None:
                raise ErreurMetier("Ligne de commande introuvable.")
            reste = d(l.quantite) - d(l.quantite_traitee)
            if qte > reste:
                raise ErreurMetier(f"Quantité reçue supérieure au reste à recevoir pour « {l.designation} » (reste : {reste}).")
            if qte <= 0:
                continue
            l.quantite_traitee = d(l.quantite_traitee) + qte
            recu += 1
            produit = self.db.get(Produit, l.produit_id) if l.produit_id else None
            if produit is not None and produit.entreprise_id == self.ent.id:
                self.pieces.stock.mouvement(produit, qte, MotifStock.ACHAT, note=f"{c.numero}" + (f" — {data.note}" if data.note else ""), utilisateur_id=self.ctx.user.id,
                                            entrepot_id=entrepot_id)
                if data.maj_prix_achat and d(l.prix_unitaire) > 0:
                    remise = d(l.prix_unitaire) * (1 - d(l.remise_pct) / 100)
                    produit.prix_achat = q(remise * d(c.taux_change), self.ent.devise)
        if not recu:
            raise ErreurMetier("Aucune quantité à réceptionner.")
        c.statut = "terminee" if all(d(l.quantite_traitee) >= d(l.quantite) for l in c.lignes) else "partielle"
        self.ctx.journaliser("commande.recue", "commande", c.id, f"{c.numero} ({c.statut})")
        self.db.commit()
        return self.get(c.id)

    def facturer(self, commande_id: int, data: FacturationIn) -> Commande | None:
        """Commande client → facture (le stock est débité à l'émission, dans l'entrepôt de la commande)."""
        c = self.get(commande_id)
        if c is None:
            return None
        if c.sens != "client":
            raise ErreurMetier("Seule une commande client peut être facturée.")
        if c.statut not in OUVERTES:
            raise ErreurMetier("Confirmez la commande avant de la facturer." if c.statut == "brouillon" else "Cette commande n'est plus ouverte.")
        piece_in = PieceIn(type_piece=TypePiece.FACTURE, client_id=c.client_id, client_nom=c.tiers_nom, devise=c.devise, notes=c.notes or f"Commande {c.numero}",
                           entrepot_id=c.entrepot_id, emettre=data.emettre,
                           lignes=[LigneIn(produit_id=l.produit_id, designation=l.designation, quantite=l.quantite, unite=l.unite, prix_unitaire=l.prix_unitaire,
                                           remise_pct=l.remise_pct, tva_taux=l.tva_taux) for l in c.lignes])
        try:
            piece = self.pieces.creer_piece(piece_in)
        except ValueError as exc:          # PieceError, stock insuffisant, entrepôt inconnu…
            self.db.rollback()
            raise ErreurMetier(str(exc)) from exc
        c = self.get(commande_id)
        c.piece_id = piece.id
        c.statut = "terminee"
        for l in c.lignes:
            l.quantite_traitee = l.quantite
        self.ctx.journaliser("commande.facturee", "commande", c.id, piece.numero or c.numero)
        self.db.commit()
        return self.get(c.id)
