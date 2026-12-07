"""Devis → facture → encaissements → avoirs. Totaux toujours recalculés côté serveur."""
import secrets
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from core.dependencies import Ctx
from core.money import d, q, q_qte
from core.temps import aujourdhui
from models.clients import Client
from models.piece import Encaissement, LignePiece, ModePaiement, Piece, StatutPiece, TypePiece
from models.produit import Produit
from models.stock import MotifStock
from schemas.piece import EncaissementIn, LigneIn, PieceIn, PieceUpdate, VenteRapideIn
from services.fx_service import FxService
from services.numerotation import prochain_numero
from services.stock_service import StockService
from services.usage_service import UsageService

STATUTS_OUVERTS = (StatutPiece.EMIS, StatutPiece.PARTIEL)


class PieceError(ValueError):
    """Erreur métier (affichée telle quelle à l'utilisateur)."""


class PieceService:
    def __init__(self, ctx: Ctx):
        self.ctx, self.db, self.ent = ctx, ctx.db, ctx.entreprise
        self.fx = FxService(ctx.db)
        self.stock = StockService(ctx.db, ctx.entreprise)

    def _aujourdhui(self) -> date:
        return aujourdhui(self.ent.fuseau)

    # ------------------------------------------------------------------ lecture
    def _requete(self):
        return select(Piece).where(Piece.entreprise_id == self.ent.id).options(selectinload(Piece.lignes), selectinload(Piece.encaissements))

    def get_piece_par_id(self, piece_id: int) -> Piece | None:
        return self.db.execute(self._requete().where(Piece.id == piece_id)).scalar_one_or_none()

    def lister(self, type_piece: TypePiece | None = None, statut: str | None = None, client_id: int | None = None, q_texte: str | None = None,
               du: date | None = None, au: date | None = None, limite: int = 50, decalage: int = 0) -> tuple[list[Piece], int]:
        cond = [Piece.entreprise_id == self.ent.id]
        if type_piece:
            cond.append(Piece.type_piece == type_piece)
        if statut == "en_retard":
            cond += [Piece.type_piece == TypePiece.FACTURE, Piece.statut.in_(STATUTS_OUVERTS), Piece.date_echeance < self._aujourdhui()]
        elif statut == "a_encaisser":
            cond += [Piece.type_piece == TypePiece.FACTURE, Piece.statut.in_(STATUTS_OUVERTS)]
        elif statut:
            cond.append(Piece.statut == StatutPiece(statut))
        if client_id:
            cond.append(Piece.client_id == client_id)
        if q_texte:
            motif = f"%{q_texte.strip()}%"
            cond.append(or_(Piece.numero.ilike(motif), Piece.client_nom.ilike(motif)))
        if du:
            cond.append(Piece.date_emission >= du)
        if au:
            cond.append(Piece.date_emission <= au)
        total = self.db.execute(select(func.count()).select_from(Piece).where(*cond)).scalar_one()
        lignes = self.db.execute(select(Piece).where(*cond).order_by(Piece.date_emission.desc(), Piece.id.desc()).limit(limite).offset(decalage)).scalars().all()
        return list(lignes), total

    # ------------------------------------------------------------------ calculs
    def _calculer(self, lignes_in: list[LigneIn], devise: str) -> tuple[list[LignePiece], Decimal, Decimal, Decimal]:
        ids = [l.produit_id for l in lignes_in if l.produit_id]
        produits = {}
        if ids:
            produits = {p.id: p for p in self.db.execute(select(Produit).where(Produit.entreprise_id == self.ent.id, Produit.id.in_(ids))).scalars()}
        sortie, ht_total, tva_total = [], Decimal(0), Decimal(0)
        for i, l in enumerate(lignes_in):
            p = produits.get(l.produit_id) if l.produit_id else None
            if l.produit_id and p is None:
                raise PieceError("Produit introuvable.")
            designation = (l.designation or (p.nom if p else "")).strip()
            if not designation:
                raise PieceError("Chaque ligne doit avoir une désignation ou un produit.")
            if l.prix_unitaire is not None:
                pu = d(l.prix_unitaire)
            elif p is not None:
                pu = self.fx.convertir(p.prix_vente, self.ent.devise, devise) if devise != self.ent.devise else d(p.prix_vente)
            else:
                pu = Decimal(0)
            qte = q_qte(l.quantite)
            brut = qte * pu
            ht = q(brut - brut * d(l.remise_pct) / 100, devise)
            taux_tva = d(l.tva_taux) if l.tva_taux is not None else (d(p.tva) if p is not None and p.tva is not None else d(self.ent.tva_defaut))
            tva = q(ht * taux_tva / 100, devise)
            cout = d(p.prix_achat) if p is not None else Decimal(0)          # instantané en devise de l'entreprise
            sortie.append(LignePiece(produit_id=p.id if p else None, position=i, designation=designation[:255], quantite=qte,
                                     unite=l.unite or (p.unite if p else None), prix_unitaire=pu, remise_pct=d(l.remise_pct), tva_taux=taux_tva,
                                     cout_unitaire=cout, total_ht=ht, total_tva=tva, total_ttc=ht + tva))
            ht_total += ht
            tva_total += tva
        return sortie, ht_total, tva_total, ht_total + tva_total

    def _client(self, client_id: int | None, client_nom: str | None) -> tuple[int | None, str | None]:
        if client_id is None:
            return None, (client_nom or None)
        c = self.db.execute(select(Client).where(Client.id == client_id, Client.entreprise_id == self.ent.id)).scalar_one_or_none()
        if c is None:
            raise PieceError("Client introuvable.")
        return c.id, c.nom

    def _devise(self, devise: str | None) -> tuple[str, Decimal]:
        devise = (devise or self.ent.devise).upper()
        try:
            return devise, self.fx.taux(devise, self.ent.devise)
        except ValueError as exc:
            raise PieceError(str(exc)) from exc

    # ------------------------------------------------------------------ création / modification
    def creer_piece(self, data: PieceIn, canal: str = "web", cle_idempotence: str | None = None) -> Piece:
        compte = canal not in ("caisse", "hors_ligne") and data.type_piece != TypePiece.AVOIR   # les tickets de caisse ne comptent pas dans le quota
        if compte:
            UsageService(self.db, self.ent.id).verifier(self.ctx.limites, "pieces_mois")
        devise, taux = self._devise(data.devise)
        client_id, client_nom = self._client(data.client_id, data.client_nom)
        jour = data.date_emission or self._aujourdhui()
        lignes, ht, tva, total = self._calculer(data.lignes, devise)
        if data.entrepot_id is not None:
            self.stock.entrepot(data.entrepot_id)        # lève ErreurMetier si l'entrepôt n'appartient pas à l'entreprise
        echeance = data.date_echeance
        if echeance is None:
            echeance = jour + timedelta(days=30 if data.type_piece == TypePiece.DEVIS else self.ent.delai_paiement_jours)
        piece = Piece(entreprise_id=self.ent.id, type_piece=data.type_piece, statut=StatutPiece.BROUILLON, client_id=client_id, client_nom=client_nom,
                      devise=devise, taux_change=taux, sous_total=ht, total_tva=tva, total=total, date_emission=jour, date_echeance=echeance,
                      notes=data.notes, conditions=data.conditions or self.ent.conditions_defaut, canal=canal, cle_idempotence=cle_idempotence, entrepot_id=data.entrepot_id,
                      jeton_public=secrets.token_urlsafe(16), cree_par=self.ctx.user.id, lignes=lignes)
        self.db.add(piece)
        self.db.flush()
        if compte:
            UsageService(self.db, self.ent.id).ajouter(pieces=1)
        self.ctx.journaliser("piece.creee", "piece", piece.id, data.type_piece.value)
        if data.emettre:
            self._emettre(piece)
        self.db.commit()
        return self.get_piece_par_id(piece.id)

    def modifier_piece(self, piece_id: int, data: PieceUpdate) -> Piece | None:
        piece = self.get_piece_par_id(piece_id)
        if piece is None:
            return None
        champs = data.model_dump(exclude_unset=True)
        if piece.statut != StatutPiece.BROUILLON:
            if set(champs) - {"notes", "conditions"}:
                raise PieceError("Une pièce émise n'est plus modifiable : créez un avoir ou une nouvelle pièce.")
        if "devise" in champs and champs["devise"]:
            piece.devise, piece.taux_change = self._devise(champs["devise"])
        if "client_id" in champs or "client_nom" in champs:
            piece.client_id, piece.client_nom = self._client(champs.get("client_id"), champs.get("client_nom", piece.client_nom))
        for k in ("date_emission", "date_echeance", "notes", "conditions"):
            if k in champs:
                setattr(piece, k, champs[k])
        if data.lignes is not None:
            for l in list(piece.lignes):
                self.db.delete(l)
            self.db.flush()
            piece.lignes, piece.sous_total, piece.total_tva, piece.total = self._calculer(data.lignes, piece.devise)
        self.ctx.journaliser("piece.modifiee", "piece", piece.id)
        self.db.commit()
        return self.get_piece_par_id(piece.id)

    def supprimer_brouillon(self, piece_id: int) -> bool:
        piece = self.get_piece_par_id(piece_id)
        if piece is None:
            return False
        if piece.statut != StatutPiece.BROUILLON:
            raise PieceError("Seuls les brouillons peuvent être supprimés ; annulez ou créez un avoir.")
        self.db.delete(piece)
        self.ctx.journaliser("piece.supprimee", "piece", piece_id)
        self.db.commit()
        return True

    # ------------------------------------------------------------------ workflow
    def _emettre(self, piece: Piece) -> None:
        if piece.statut != StatutPiece.BROUILLON:
            raise PieceError("Cette pièce est déjà émise.")
        if not piece.lignes:
            raise PieceError("Ajoutez au moins une ligne avant d'émettre.")
        if piece.type_piece == TypePiece.AVOIR and piece.source_piece_id is None:
            raise PieceError("Un avoir doit être rattaché à une facture.")
        piece.numero = prochain_numero(self.db, self.ent, piece.type_piece, piece.date_emission)
        piece.statut = StatutPiece.EMIS
        if piece.type_piece in (TypePiece.FACTURE, TypePiece.AVOIR):
            sens = Decimal(-1) if piece.type_piece == TypePiece.FACTURE else Decimal(1)
            motif = MotifStock.VENTE if piece.type_piece == TypePiece.FACTURE else MotifStock.RETOUR
            for l in piece.lignes:
                if l.produit_id:
                    produit = self.db.get(Produit, l.produit_id)
                    if produit is not None:
                        self.stock.mouvement(produit, sens * Decimal(l.quantite), motif, piece_id=piece.id, note=piece.numero, utilisateur_id=self.ctx.user.id,
                                             entrepot_id=piece.entrepot_id)
        if piece.type_piece == TypePiece.AVOIR:
            self._appliquer_avoir(piece)
        elif piece.total == 0 and piece.type_piece == TypePiece.FACTURE:
            piece.statut = StatutPiece.PAYE
        self.ctx.journaliser("piece.emise", "piece", piece.id, piece.numero)

    def emettre(self, piece_id: int) -> Piece | None:
        piece = self.get_piece_par_id(piece_id)
        if piece is None:
            return None
        self._emettre(piece)
        self.db.commit()
        return self.get_piece_par_id(piece_id)

    def _appliquer_avoir(self, avoir: Piece) -> None:
        """Un avoir émis réduit le solde de la facture d'origine (jusqu'à concurrence du solde restant)."""
        facture = self.db.get(Piece, avoir.source_piece_id)
        if facture is None or facture.entreprise_id != self.ent.id:
            return
        applicable = min(Decimal(avoir.total), max(facture.solde, Decimal(0)))
        if applicable > 0:
            facture.encaissements.append(Encaissement(entreprise_id=self.ent.id, piece_id=facture.id, montant=applicable, mode=ModePaiement.AUTRE,
                                                      reference=avoir.numero, date_paiement=self._aujourdhui(), note="Avoir", avoir_piece_id=avoir.id,
                                                      utilisateur_id=self.ctx.user.id))
            self.db.flush()
            self._recalculer_paiement(facture)
        avoir.statut = StatutPiece.PAYE

    def decider_devis(self, piece_id: int, accepte: bool) -> Piece | None:
        piece = self.get_piece_par_id(piece_id)
        if piece is None:
            return None
        if piece.type_piece != TypePiece.DEVIS or piece.statut not in (StatutPiece.EMIS, StatutPiece.ACCEPTE, StatutPiece.REFUSE):
            raise PieceError("Seul un devis émis peut être accepté ou refusé.")
        piece.statut = StatutPiece.ACCEPTE if accepte else StatutPiece.REFUSE
        self.ctx.journaliser("devis.accepte" if accepte else "devis.refuse", "piece", piece.id)
        self.db.commit()
        return self.get_piece_par_id(piece_id)

    def convertir_devis(self, piece_id: int, emettre: bool = False) -> Piece | None:
        devis = self.get_piece_par_id(piece_id)
        if devis is None:
            return None
        if devis.type_piece != TypePiece.DEVIS:
            raise PieceError("Seul un devis peut être converti en facture.")
        if devis.statut in (StatutPiece.BROUILLON, StatutPiece.REFUSE, StatutPiece.ANNULE):
            raise PieceError("Émettez ou faites accepter le devis avant de le convertir.")
        deja = self.db.execute(select(Piece.id).where(Piece.source_piece_id == devis.id, Piece.type_piece == TypePiece.FACTURE, Piece.statut != StatutPiece.ANNULE)).first()
        if deja:
            raise PieceError("Ce devis a déjà été converti en facture.")
        data = PieceIn(type_piece=TypePiece.FACTURE, client_id=devis.client_id, client_nom=devis.client_nom, devise=devis.devise, notes=devis.notes,
                       conditions=devis.conditions,
                       lignes=[LigneIn(produit_id=l.produit_id, designation=l.designation, quantite=l.quantite, unite=l.unite, prix_unitaire=l.prix_unitaire,
                                       remise_pct=l.remise_pct, tva_taux=l.tva_taux) for l in devis.lignes])
        facture = self.creer_piece(data)
        facture = self.db.get(Piece, facture.id)
        facture.source_piece_id = devis.id
        devis.statut = StatutPiece.ACCEPTE
        if emettre:
            self._emettre(facture)
        self.ctx.journaliser("devis.converti", "piece", devis.id, facture.numero or "")
        self.db.commit()
        return self.get_piece_par_id(facture.id)

    def creer_avoir(self, facture_id: int) -> Piece | None:
        facture = self.get_piece_par_id(facture_id)
        if facture is None:
            return None
        if facture.type_piece != TypePiece.FACTURE or facture.statut in (StatutPiece.BROUILLON, StatutPiece.ANNULE):
            raise PieceError("Un avoir se crée à partir d'une facture émise.")
        data = PieceIn(type_piece=TypePiece.AVOIR, client_id=facture.client_id, client_nom=facture.client_nom, devise=facture.devise,
                       notes=f"Avoir sur facture {facture.numero}", entrepot_id=facture.entrepot_id,
                       lignes=[LigneIn(produit_id=l.produit_id, designation=l.designation, quantite=l.quantite, unite=l.unite, prix_unitaire=l.prix_unitaire,
                                       remise_pct=l.remise_pct, tva_taux=l.tva_taux) for l in facture.lignes])
        avoir = self.creer_piece(data)
        self.db.get(Piece, avoir.id).source_piece_id = facture.id
        self.db.commit()
        return self.get_piece_par_id(avoir.id)

    def annuler(self, piece_id: int) -> Piece | None:
        piece = self.get_piece_par_id(piece_id)
        if piece is None:
            return None
        if piece.statut in (StatutPiece.ANNULE, StatutPiece.BROUILLON):
            raise PieceError("Rien à annuler : supprimez le brouillon." if piece.statut == StatutPiece.BROUILLON else "Déjà annulée.")
        if piece.type_piece == TypePiece.FACTURE:
            if any(not e.annule for e in piece.encaissements):
                raise PieceError("Cette facture a des règlements : annulez-les d'abord ou créez un avoir.")
            for l in piece.lignes:
                if l.produit_id:
                    produit = self.db.get(Produit, l.produit_id)
                    if produit is not None:
                        self.stock.mouvement(produit, Decimal(l.quantite), MotifStock.ANNULATION, piece_id=piece.id, note=piece.numero, utilisateur_id=self.ctx.user.id,
                                             entrepot_id=piece.entrepot_id)
        elif piece.type_piece == TypePiece.AVOIR:
            raise PieceError("Un avoir émis ne peut pas être annulé.")
        piece.statut = StatutPiece.ANNULE
        self.ctx.journaliser("piece.annulee", "piece", piece.id, piece.numero)
        self.db.commit()
        return self.get_piece_par_id(piece_id)

    # ------------------------------------------------------------------ encaissements
    def _recalculer_paiement(self, piece: Piece) -> None:
        paye = sum((Decimal(e.montant) for e in piece.encaissements if not e.annule), Decimal(0))
        piece.montant_paye = q(paye, piece.devise)
        if piece.statut in (StatutPiece.EMIS, StatutPiece.PARTIEL, StatutPiece.PAYE) and piece.type_piece == TypePiece.FACTURE:
            if piece.montant_paye >= piece.total:
                piece.statut = StatutPiece.PAYE
            elif piece.montant_paye > 0:
                piece.statut = StatutPiece.PARTIEL
            else:
                piece.statut = StatutPiece.EMIS

    def encaisser(self, piece_id: int, data: EncaissementIn) -> Piece | None:
        piece = self.get_piece_par_id(piece_id)
        if piece is None:
            return None
        if piece.type_piece != TypePiece.FACTURE or piece.statut not in STATUTS_OUVERTS:
            raise PieceError("Seule une facture émise et non soldée peut recevoir un règlement.")
        montant = q(data.montant, piece.devise)
        if montant > q(piece.solde, piece.devise):
            raise PieceError(f"Le règlement dépasse le solde restant ({q(piece.solde, piece.devise)} {piece.devise}).")
        piece.encaissements.append(Encaissement(entreprise_id=self.ent.id, piece_id=piece.id, montant=montant, mode=data.mode, reference=data.reference,
                                                date_paiement=data.date_paiement or self._aujourdhui(), note=data.note, utilisateur_id=self.ctx.user.id))
        self.db.flush()
        self._recalculer_paiement(piece)
        self.ctx.journaliser("encaissement.cree", "piece", piece.id, f"{montant} {piece.devise}")
        self.db.commit()
        return self.get_piece_par_id(piece_id)

    def annuler_encaissement(self, piece_id: int, encaissement_id: int) -> Piece | None:
        piece = self.get_piece_par_id(piece_id)
        if piece is None:
            return None
        enc = next((e for e in piece.encaissements if e.id == encaissement_id), None)
        if enc is None:
            return None
        if enc.avoir_piece_id:
            raise PieceError("Ce règlement provient d'un avoir : il ne peut pas être annulé ici.")
        enc.annule = True
        self.db.flush()
        self._recalculer_paiement(piece)
        self.ctx.journaliser("encaissement.annule", "piece", piece.id, str(enc.montant))
        self.db.commit()
        return self.get_piece_par_id(piece_id)

    # ------------------------------------------------------------------ caisse
    def vente_rapide(self, data: VenteRapideIn) -> tuple[Piece, bool]:
        """Vente comptoir en une transaction. Idempotente : rejouer la même clé renvoie la vente existante."""
        if data.cle_idempotence:
            existante = self.db.execute(self._requete().where(Piece.cle_idempotence == data.cle_idempotence)).scalar_one_or_none()
            if existante is not None:
                return existante, False
        jour = data.date_emission or self._aujourdhui()
        # Contrôles AVANT toute écriture : la vente est tout-ou-rien.
        _, _, _, total_prevu = self._calculer(data.lignes, self.ent.devise)
        _, nom_client = self._client(data.client_id, data.client_nom)
        prevus = data.paiements or ([EncaissementIn(montant=total_prevu, mode=data.mode)] if total_prevu > 0 and not data.a_credit else [])
        paye_prevu = sum((q(p.montant, self.ent.devise) for p in prevus), Decimal(0))
        if paye_prevu > total_prevu:
            raise PieceError("Le montant encaissé dépasse le total de la vente.")
        if paye_prevu < total_prevu and data.client_id is None:
            raise PieceError("Choisissez un client pour enregistrer une vente à crédit.")
        try:
            piece = self.creer_piece(PieceIn(type_piece=TypePiece.FACTURE, client_id=data.client_id, client_nom=data.client_nom, lignes=data.lignes,
                                             date_emission=jour, date_echeance=jour, notes=data.notes, emettre=True, entrepot_id=data.entrepot_id),
                                     canal="caisse" if data.date_emission is None else "hors_ligne", cle_idempotence=data.cle_idempotence)
        except IntegrityError:           # deux requêtes simultanées avec la même clé
            self.db.rollback()
            existante = self.db.execute(self._requete().where(Piece.cle_idempotence == data.cle_idempotence)).scalar_one()
            return existante, False
        paiements = data.paiements or ([EncaissementIn(montant=piece.total, mode=data.mode)] if piece.total > 0 and not data.a_credit else [])
        for p in paiements:        # vente saisie hors ligne : l'encaissement est daté du jour de la vente, pas de la synchronisation
            piece = self.encaisser(piece.id, p if p.date_paiement else p.model_copy(update={"date_paiement": jour}))
        return piece, True

    # ------------------------------------------------------------------ relances
    def enregistrer_relance(self, piece: Piece) -> None:
        from datetime import datetime, timezone
        piece.nb_relances = (piece.nb_relances or 0) + 1
        piece.derniere_relance = datetime.now(timezone.utc)
        self.ctx.journaliser("relance.envoyee", "piece", piece.id)
        self.db.commit()
