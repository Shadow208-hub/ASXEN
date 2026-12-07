from decimal import Decimal

from sqlalchemy import select

from models.clients import Client, Fournisseur
from models.piece import Piece, StatutPiece, TypePiece
from services.crud import CrudEntreprise
from datetime import date


class ClientService(CrudEntreprise[Client]):
    modele = Client
    champs_recherche = ("nom", "contact", "email", "telephone")

    # noms historiques
    creer_client = CrudEntreprise.creer
    get_client_par_id = CrudEntreprise.get_par_id
    modifier_client = CrudEntreprise.modifier
    supprimer_client = CrudEntreprise.supprimer

    def soldes(self, ids: list[int] | None = None) -> dict[int, dict]:
        """Créances ouvertes par client, en devise de l'entreprise (taux figé à l'émission)."""
        q = select(Piece).where(Piece.entreprise_id == self.eid, Piece.client_id.is_not(None), Piece.type_piece == TypePiece.FACTURE,
                                Piece.statut.in_((StatutPiece.EMIS, StatutPiece.PARTIEL, StatutPiece.PAYE)))
        if ids is not None:
            q = q.where(Piece.client_id.in_(ids))
        res: dict[int, dict] = {}
        aujourdhui = date.today()
        for p in self.db.execute(q).scalars():
            r = res.setdefault(p.client_id, {"solde": Decimal(0), "en_retard": Decimal(0), "ca_total": Decimal(0)})
            r["ca_total"] += Decimal(p.sous_total) * Decimal(p.taux_change)
            if p.statut in (StatutPiece.EMIS, StatutPiece.PARTIEL):
                reste = p.solde * Decimal(p.taux_change)
                r["solde"] += reste
                if p.date_echeance and p.date_echeance < aujourdhui:
                    r["en_retard"] += reste
        return res


class FournisseurService(CrudEntreprise[Fournisseur]):
    modele = Fournisseur
    champs_recherche = ("nom", "email")
    creer_fournisseur = CrudEntreprise.creer
    lister_fournisseurs = CrudEntreprise.lister
