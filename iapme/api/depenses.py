from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select

from core.dependencies import Ctx, get_ctx
from models.depense import CATEGORIES_DEPENSES, Depense
from schemas.depense import DepenseIn, DepenseOut
from services.depense_service import DepenseService
from ._outils import introuvable, liste

router = APIRouter()


@router.get("")
def lister(q: str | None = None, categorie: str | None = None, du: date | None = None, au: date | None = None, limite: int = Query(100, ge=1, le=500),
           decalage: int = Query(0, ge=0), ctx: Ctx = Depends(get_ctx)):
    extra = []
    if categorie:
        extra.append(Depense.categorie == categorie)
    if du:
        extra.append(Depense.date_depense >= du)
    if au:
        extra.append(Depense.date_depense <= au)
    items, total = DepenseService(ctx.db, ctx.entreprise.id).lister(q, limite, decalage, actifs=False, extra=extra)
    return liste([DepenseOut.model_validate(d) for d in items], total)


@router.get("/categories")
def categories():
    return CATEGORIES_DEPENSES


@router.post("", response_model=DepenseOut, status_code=201)
def creer(payload: DepenseIn, ctx: Ctx = Depends(get_ctx)):
    try:
        return DepenseService(ctx.db, ctx.entreprise.id).creer_depense(ctx, payload.model_dump())
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.patch("/{depense_id}", response_model=DepenseOut)
def modifier(depense_id: int, payload: DepenseIn, ctx: Ctx = Depends(get_ctx)):
    d = DepenseService(ctx.db, ctx.entreprise.id).get_par_id(depense_id)
    if d is None:
        raise introuvable("Dépense")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(d, k, v)
    ctx.db.commit()
    return d


@router.delete("/{depense_id}", status_code=204)
def supprimer(depense_id: int, ctx: Ctx = Depends(get_ctx)):
    if not DepenseService(ctx.db, ctx.entreprise.id).supprimer(depense_id):
        raise introuvable("Dépense")


@router.get("/stats/categories")
def stats(du: date | None = None, au: date | None = None, ctx: Ctx = Depends(get_ctx)):
    from collections import defaultdict
    from decimal import Decimal
    q = select(Depense).where(Depense.entreprise_id == ctx.entreprise.id)
    if du:
        q = q.where(Depense.date_depense >= du)
    if au:
        q = q.where(Depense.date_depense <= au)
    tot: dict[str, Decimal] = defaultdict(Decimal)
    for d in ctx.db.execute(q).scalars():
        tot[d.categorie] += Decimal(d.montant_ht) * Decimal(d.taux_change)
    return [{"categorie": k, "montant": float(v)} for k, v in sorted(tot.items(), key=lambda kv: kv[1], reverse=True)]
