from fastapi import APIRouter, Depends, HTTPException, Query

from core.dependencies import Ctx, get_ctx, require_gestion
from schemas.produit import AjustementStock, ProduitCreate, ProduitOut, ProduitUpdate
from services.produit_service import ProduitService
from services.stock_service import StockService
from ._outils import introuvable, liste

router = APIRouter()


@router.get("")
def lister(q: str | None = None, categorie: str | None = None, stock_bas: bool = False, inactifs: bool = False, limite: int = Query(100, ge=1, le=500),
           decalage: int = Query(0, ge=0), ctx: Ctx = Depends(get_ctx)):
    from models.produit import Produit
    svc = ProduitService(ctx.db, ctx.entreprise.id)
    extra = []
    if categorie:
        extra.append(Produit.categorie == categorie)
    if stock_bas:
        extra += [Produit.suivi_stock.is_(True), Produit.seuil_alerte > 0, Produit.stock <= Produit.seuil_alerte]
    items, total = svc.lister(q, limite, decalage, actifs=not inactifs, extra=extra)
    return liste([ProduitOut.model_validate(p) for p in items], total)


@router.get("/categories")
def categories(ctx: Ctx = Depends(get_ctx)):
    return ProduitService(ctx.db, ctx.entreprise.id).categories()


@router.get("/code/{code}", response_model=ProduitOut)
def par_code(code: str, ctx: Ctx = Depends(get_ctx)):
    p = ProduitService(ctx.db, ctx.entreprise.id).par_code(code)
    if p is None:
        raise introuvable("Produit")
    return p


@router.post("", response_model=ProduitOut, status_code=201)
def creer(payload: ProduitCreate, ctx: Ctx = Depends(require_gestion)):
    donnees = payload.model_dump(exclude={"stock_initial"})
    try:
        return ProduitService(ctx.db, ctx.entreprise.id).creer_avec_stock(ctx, donnees, payload.stock_initial)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get("/{produit_id}", response_model=ProduitOut)
def lire(produit_id: int, ctx: Ctx = Depends(get_ctx)):
    p = ProduitService(ctx.db, ctx.entreprise.id).get_par_id(produit_id)
    if p is None:
        raise introuvable("Produit")
    return p


@router.patch("/{produit_id}", response_model=ProduitOut)
def modifier(produit_id: int, payload: ProduitUpdate, ctx: Ctx = Depends(require_gestion)):
    champs = payload.model_dump(exclude_unset=True)
    for k in ("reference", "code_barres"):
        if champs.get(k) == "":
            champs[k] = None
    try:
        p = ProduitService(ctx.db, ctx.entreprise.id).modifier(produit_id, champs)
    except Exception as exc:
        ctx.db.rollback()
        raise HTTPException(409, "Cette référence existe déjà.") from exc
    if p is None:
        raise introuvable("Produit")
    return p


@router.delete("/{produit_id}", status_code=204)
def supprimer(produit_id: int, ctx: Ctx = Depends(require_gestion)):
    if not ProduitService(ctx.db, ctx.entreprise.id).supprimer(produit_id):
        raise introuvable("Produit")


@router.post("/{produit_id}/stock", response_model=ProduitOut)
def ajuster_stock(produit_id: int, payload: AjustementStock, ctx: Ctx = Depends(require_gestion)):
    try:
        p = StockService(ctx.db, ctx.entreprise).ajuster(produit_id, payload.delta, payload.nouveau_stock, payload.motif, payload.note, ctx.user.id)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    if p is None:
        raise introuvable("Produit")
    return p


@router.get("/{produit_id}/mouvements")
def mouvements(produit_id: int, ctx: Ctx = Depends(get_ctx)):
    return [{"id": m.id, "delta": float(m.delta), "stock_apres": float(m.stock_apres), "motif": m.motif.value, "note": m.note, "date": m.created_at, "piece_id": m.piece_id}
            for m in StockService(ctx.db, ctx.entreprise).lister_mouvements(produit_id, 50)]
