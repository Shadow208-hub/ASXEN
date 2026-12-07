"""Tâches périodiques : taux de change et relances automatiques par e-mail (plans qui l'incluent)."""
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from models.clients import Client
from models.entreprise import Entreprise
from models.piece import Piece, StatutPiece, TypePiece
from models.systeme import Journal
from services import email_service, messages
from services.billing.plans import limites, plan_effectif
from services.fx_service import FxService

log = logging.getLogger("iapme.maintenance")
INTERVALLE_RELANCE_JOURS = 7
MAX_RELANCES = 3


def relances_automatiques(db: Session) -> int:
    if not email_service.configure():
        return 0
    envoyees = 0
    seuil = datetime.now(timezone.utc) - timedelta(days=INTERVALLE_RELANCE_JOURS)
    for ent in db.execute(select(Entreprise).where(Entreprise.relances_auto.is_(True), Entreprise.is_active.is_(True))).scalars():
        plan, _ = plan_effectif(ent)
        if not limites(plan).get("relances_auto"):
            continue
        for p in db.execute(select(Piece).where(Piece.entreprise_id == ent.id, Piece.type_piece == TypePiece.FACTURE, Piece.statut.in_((StatutPiece.EMIS, StatutPiece.PARTIEL)),
                                                Piece.date_echeance < datetime.now(timezone.utc).date(), Piece.nb_relances < MAX_RELANCES)).scalars():
            derniere = p.derniere_relance if p.derniere_relance is None or p.derniere_relance.tzinfo else p.derniere_relance.replace(tzinfo=timezone.utc)
            client = db.get(Client, p.client_id) if p.client_id else None
            if not client or not client.email or (derniere and derniere > seuil):
                continue
            if email_service.envoyer(client.email, f"{ent.nom} — {p.numero}", messages.message("relance", p, ent)):
                p.nb_relances += 1
                p.derniere_relance = datetime.now(timezone.utc)
                db.add(Journal(entreprise_id=ent.id, action="relance.auto", entite="piece", entite_id=p.id, detail=client.email))
                envoyees += 1
    db.commit()
    return envoyees


def cycle(db: Session) -> None:
    fx = FxService(db)
    if fx.doit_rafraichir():
        n = fx.rafraichir()
        log.info("Taux de change : %s devises mises à jour", n)
    from services.billing.facturation_service import FacturationService
    n = FacturationService.reconcilier(db)
    if n:
        log.info("Paiements en attente relus auprès des prestataires : %s", n)
    n = relances_automatiques(db)
    if n:
        log.info("%s relance(s) automatique(s) envoyée(s)", n)
