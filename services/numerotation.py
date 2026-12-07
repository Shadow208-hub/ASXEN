"""Numérotation séquentielle sans trou par entreprise, type de pièce et année (exigence de nombreux pays)."""
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from models.entreprise import Entreprise
from models.piece import TypePiece
from models.systeme import Sequence


def prochain_numero(db: Session, entreprise: Entreprise, type_piece: TypePiece, jour: date) -> str:
    prefixe = {TypePiece.FACTURE: entreprise.prefixe_facture, TypePiece.DEVIS: entreprise.prefixe_devis, TypePiece.AVOIR: entreprise.prefixe_avoir}[type_piece]
    cle = f"{type_piece.value}-{jour.year}"
    seq = db.execute(select(Sequence).where(Sequence.entreprise_id == entreprise.id, Sequence.cle == cle).with_for_update()).scalar_one_or_none()
    if seq is None:
        seq = Sequence(entreprise_id=entreprise.id, cle=cle, valeur=0)
        db.add(seq)
        db.flush()
    seq.valeur += 1
    db.flush()
    return f"{prefixe}-{jour.year}-{seq.valeur:04d}"


def prochain_code(db: Session, entreprise_id: int, cle: str, prefixe: str, jour: date, largeur: int = 4) -> str:
    """Compteur annuel générique sans trou (commandes, lots…) : PREFIXE-AAAA-0001."""
    cle_annuelle = f"{cle}-{jour.year}"
    seq = db.execute(select(Sequence).where(Sequence.entreprise_id == entreprise_id, Sequence.cle == cle_annuelle).with_for_update()).scalar_one_or_none()
    if seq is None:
        seq = Sequence(entreprise_id=entreprise_id, cle=cle_annuelle, valeur=0)
        db.add(seq)
        db.flush()
    seq.valeur += 1
    db.flush()
    return f"{prefixe}-{jour.year}-{seq.valeur:0{largeur}d}"
