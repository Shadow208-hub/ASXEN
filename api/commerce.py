"""Module Commerce et distribution."""
from fastapi import APIRouter, Depends, Query

from core.dependencies import Ctx, acces
from schemas.site import TransfertIn
from services.commerce_service import CommerceService

router = APIRouter()
LIRE = acces("commerce.lire", "commerce")


@router.get("/apercu")
def apercu(ctx: Ctx = Depends(LIRE)):
    return CommerceService(ctx).apercu()


@router.get("/ventes-par-site")
def ventes_par_site(jours: int = Query(30, ge=1, le=366), ctx: Ctx = Depends(LIRE)):
    return CommerceService(ctx).ventes_par_site(jours)


@router.get("/reappro")
def reappro(fenetre: int = Query(60, ge=7, le=366), couverture: int = Query(30, ge=7, le=180), ctx: Ctx = Depends(LIRE)):
    return CommerceService(ctx).reappro(fenetre, couverture)


@router.get("/transferts")
def transferts(ctx: Ctx = Depends(LIRE)):
    return CommerceService(ctx).lister_transferts()


@router.post("/transferts", status_code=201)
def transferer(payload: TransfertIn, ctx: Ctx = Depends(acces("stock.transferer", "commerce"))):
    t = CommerceService(ctx).transferer(payload.produit_id, payload.depuis_entrepot_id, payload.vers_entrepot_id, payload.quantite, payload.note)
    return {"id": t.id, "quantite": float(t.quantite)}
