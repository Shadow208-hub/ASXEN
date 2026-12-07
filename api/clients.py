from fastapi import APIRouter, Depends, HTTPException, Query

from core.dependencies import Ctx, get_ctx
from models.clients import Client
from models.piece import Piece, StatutPiece, TypePiece
from schemas.client import ClientCreate, ClientOut, ClientUpdate, FournisseurIn, FournisseurOut
from schemas.piece import PieceResume
from services.client_service import ClientService, FournisseurService
from services.usage_service import UsageService
from ._outils import introuvable, liste

router = APIRouter()
router_fournisseurs = APIRouter()


def _avec_soldes(ctx: Ctx, clients: list) -> list[ClientOut]:
    soldes = ClientService(ctx.db, ctx.entreprise.id).soldes([c.id for c in clients]) if clients else {}
    sorties = []
    for c in clients:
        o = ClientOut.model_validate(c)
        s = soldes.get(c.id)
        o.solde, o.en_retard, o.ca_total = (s["solde"], s["en_retard"], s["ca_total"]) if s else (0, 0, 0)
        sorties.append(o)
    return sorties


@router.get("")
def lister(q: str | None = None, debiteurs: bool = False, limite: int = Query(50, ge=1, le=200), decalage: int = Query(0, ge=0), ctx: Ctx = Depends(get_ctx)):
    """`debiteurs=true` : uniquement les clients qui ont une créance ouverte (filtrage côté serveur, donc valable sur toutes les pages)."""
    svc = ClientService(ctx.db, ctx.entreprise.id)
    extra = []
    if debiteurs:
        ids = [cid for cid, s in svc.soldes().items() if s["solde"] > 0]
        extra.append(Client.id.in_(ids or [0]))
    clients, total = svc.lister(q, limite, decalage, extra=extra)
    return liste(_avec_soldes(ctx, clients), total)


@router.post("", response_model=ClientOut, status_code=201)
def creer(payload: ClientCreate, ctx: Ctx = Depends(get_ctx)):
    UsageService(ctx.db, ctx.entreprise.id).verifier(ctx.limites, "clients")
    c = ClientService(ctx.db, ctx.entreprise.id).creer(payload.model_dump())
    return _avec_soldes(ctx, [c])[0]


@router.get("/{client_id}")
def lire(client_id: int, ctx: Ctx = Depends(get_ctx)):
    c = ClientService(ctx.db, ctx.entreprise.id).get_par_id(client_id)
    if c is None:
        raise introuvable("Client")
    from sqlalchemy import select
    pieces = ctx.db.execute(select(Piece).where(Piece.entreprise_id == ctx.entreprise.id, Piece.client_id == c.id, Piece.statut != StatutPiece.BROUILLON)
                            .order_by(Piece.date_emission.desc(), Piece.id.desc()).limit(100)).scalars().all()
    return {"client": _avec_soldes(ctx, [c])[0], "pieces": [PieceResume.model_validate(p) for p in pieces]}


@router.patch("/{client_id}", response_model=ClientOut)
def modifier(client_id: int, payload: ClientUpdate, ctx: Ctx = Depends(get_ctx)):
    c = ClientService(ctx.db, ctx.entreprise.id).modifier(client_id, payload.model_dump(exclude_unset=True))
    if c is None:
        raise introuvable("Client")
    return _avec_soldes(ctx, [c])[0]


@router.delete("/{client_id}", status_code=204)
def supprimer(client_id: int, ctx: Ctx = Depends(get_ctx)):
    if not ClientService(ctx.db, ctx.entreprise.id).supprimer(client_id):
        raise introuvable("Client")


# --- fournisseurs -------------------------------------------------------------
@router_fournisseurs.get("")
def lister_f(q: str | None = None, ctx: Ctx = Depends(get_ctx)):
    items, total = FournisseurService(ctx.db, ctx.entreprise.id).lister(q, 200, 0)
    return liste([FournisseurOut.model_validate(i) for i in items], total)


@router_fournisseurs.post("", response_model=FournisseurOut, status_code=201)
def creer_f(payload: FournisseurIn, ctx: Ctx = Depends(get_ctx)):
    return FournisseurService(ctx.db, ctx.entreprise.id).creer(payload.model_dump())


@router_fournisseurs.delete("/{fid}", status_code=204)
def supprimer_f(fid: int, ctx: Ctx = Depends(get_ctx)):
    if not FournisseurService(ctx.db, ctx.entreprise.id).supprimer(fid):
        raise introuvable("Fournisseur")
