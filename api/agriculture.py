"""Module Agriculture et agro-industrie (cultures, opérations, récoltes, traçabilité)."""
from fastapi import APIRouter, Depends, Query

from core.dependencies import Ctx, acces
from core.exceptions import ErreurMetier
from models.agriculture import Exploitation, Parcelle, SaisonAgricole
from schemas.agriculture import (CultureIn, CultureUpdate, ExploitationIn, ExploitationUpdate, OperationIn, ParcelleIn, ParcelleUpdate, RecolteIn, SaisonIn, SaisonUpdate)
from services.agriculture_service import AgricultureService
from ._outils import introuvable, liste

router = APIRouter()
LIRE = acces("agriculture.lire", "agriculture")
ECRIRE = acces("agriculture.ecrire", "agriculture")
f = lambda x: float(x) if x is not None else None


def _expl(e) -> dict:
    return {"id": e.id, "nom": e.nom, "localisation": e.localisation, "notes": e.notes}


def _parc(p) -> dict:
    return {"id": p.id, "exploitation_id": p.exploitation_id, "nom": p.nom, "superficie_ha": f(p.superficie_ha), "type_sol": p.type_sol, "notes": p.notes}


def _saison(s) -> dict:
    return {"id": s.id, "nom": s.nom, "date_debut": s.date_debut, "date_fin": s.date_fin, "cloturee": s.cloturee}


@router.get("/apercu")
def apercu(saison_id: int | None = None, ctx: Ctx = Depends(LIRE)):
    return AgricultureService(ctx).apercu(saison_id)


# --- exploitations -------------------------------------------------------------
@router.get("/exploitations")
def lister_exploitations(ctx: Ctx = Depends(LIRE)):
    svc = AgricultureService(ctx)
    items = svc.db.query(Exploitation).filter(Exploitation.entreprise_id == ctx.entreprise.id, Exploitation.is_active.is_(True)).order_by(Exploitation.nom).all()
    return liste([_expl(e) for e in items], len(items))


@router.post("/exploitations", status_code=201)
def creer_exploitation(payload: ExploitationIn, ctx: Ctx = Depends(ECRIRE)):
    e = Exploitation(entreprise_id=ctx.entreprise.id, **payload.model_dump())
    ctx.db.add(e)
    ctx.db.flush()
    ctx.journaliser("exploitation.creee", "exploitation", e.id, e.nom)
    ctx.db.commit()
    return _expl(e)


@router.patch("/exploitations/{eid}")
def modifier_exploitation(eid: int, payload: ExploitationUpdate, ctx: Ctx = Depends(ECRIRE)):
    e = AgricultureService(ctx).get(Exploitation, eid)
    if e is None:
        raise introuvable("Exploitation")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(e, k, v)
    ctx.journaliser("exploitation.modifiee", "exploitation", e.id, e.nom)
    ctx.db.commit()
    return _expl(e)


@router.delete("/exploitations/{eid}", status_code=204)
def supprimer_exploitation(eid: int, ctx: Ctx = Depends(ECRIRE)):
    e = AgricultureService(ctx).get(Exploitation, eid)
    if e is None:
        raise introuvable("Exploitation")
    e.is_active = False
    for p in ctx.db.query(Parcelle).filter(Parcelle.exploitation_id == e.id).all():
        p.is_active = False
    ctx.journaliser("exploitation.supprimee", "exploitation", e.id, e.nom)
    ctx.db.commit()


# --- parcelles -------------------------------------------------------------------
@router.get("/parcelles")
def lister_parcelles(exploitation_id: int | None = None, ctx: Ctx = Depends(LIRE)):
    req = ctx.db.query(Parcelle).filter(Parcelle.entreprise_id == ctx.entreprise.id, Parcelle.is_active.is_(True))
    if exploitation_id:
        req = req.filter(Parcelle.exploitation_id == exploitation_id)
    items = req.order_by(Parcelle.nom).all()
    return liste([_parc(p) for p in items], len(items))


@router.post("/parcelles", status_code=201)
def creer_parcelle(payload: ParcelleIn, ctx: Ctx = Depends(ECRIRE)):
    svc = AgricultureService(ctx)
    if svc.get(Exploitation, payload.exploitation_id) is None:
        raise ErreurMetier("Exploitation introuvable.")
    p = Parcelle(entreprise_id=ctx.entreprise.id, **payload.model_dump())
    ctx.db.add(p)
    ctx.db.flush()
    ctx.journaliser("parcelle.creee", "parcelle", p.id, p.nom)
    ctx.db.commit()
    return _parc(p)


@router.patch("/parcelles/{pid}")
def modifier_parcelle(pid: int, payload: ParcelleUpdate, ctx: Ctx = Depends(ECRIRE)):
    p = AgricultureService(ctx).get(Parcelle, pid)
    if p is None:
        raise introuvable("Parcelle")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(p, k, v)
    ctx.journaliser("parcelle.modifiee", "parcelle", p.id, p.nom)
    ctx.db.commit()
    return _parc(p)


@router.delete("/parcelles/{pid}", status_code=204)
def supprimer_parcelle(pid: int, ctx: Ctx = Depends(ECRIRE)):
    p = AgricultureService(ctx).get(Parcelle, pid)
    if p is None:
        raise introuvable("Parcelle")
    p.is_active = False
    ctx.journaliser("parcelle.supprimee", "parcelle", p.id, p.nom)
    ctx.db.commit()


# --- saisons ---------------------------------------------------------------------
@router.get("/saisons")
def lister_saisons(ctx: Ctx = Depends(LIRE)):
    items = ctx.db.query(SaisonAgricole).filter(SaisonAgricole.entreprise_id == ctx.entreprise.id).order_by(SaisonAgricole.date_debut.desc(), SaisonAgricole.id.desc()).all()
    return liste([_saison(s) for s in items], len(items))


@router.post("/saisons", status_code=201)
def creer_saison(payload: SaisonIn, ctx: Ctx = Depends(ECRIRE)):
    if payload.date_fin and payload.date_fin < payload.date_debut:
        raise ErreurMetier("La fin de saison précède son début.")
    s = SaisonAgricole(entreprise_id=ctx.entreprise.id, **payload.model_dump())
    ctx.db.add(s)
    ctx.db.flush()
    ctx.journaliser("saison.creee", "saison", s.id, s.nom)
    ctx.db.commit()
    return _saison(s)


@router.patch("/saisons/{sid}")
def modifier_saison(sid: int, payload: SaisonUpdate, ctx: Ctx = Depends(ECRIRE)):
    s = AgricultureService(ctx).get(SaisonAgricole, sid)
    if s is None:
        raise introuvable("Saison")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(s, k, v)
    ctx.journaliser("saison.modifiee", "saison", s.id, s.nom)
    ctx.db.commit()
    return _saison(s)


# --- cultures --------------------------------------------------------------------
@router.get("/cultures")
def lister_cultures(parcelle_id: int | None = None, saison_id: int | None = None, statut: str | None = Query(None, pattern="^(planifiee|en_cours|recoltee|abandonnee|actives)$"),
                    ctx: Ctx = Depends(LIRE)):
    items = AgricultureService(ctx).lister_cultures(parcelle_id, saison_id, statut)
    return liste(items, len(items))


@router.post("/cultures", status_code=201)
def creer_culture(payload: CultureIn, ctx: Ctx = Depends(ECRIRE)):
    svc = AgricultureService(ctx)
    c = svc.creer_culture(payload)
    return svc.detail_culture(c.id)


@router.get("/cultures/{cid}")
def lire_culture(cid: int, ctx: Ctx = Depends(LIRE)):
    r = AgricultureService(ctx).detail_culture(cid)
    if r is None:
        raise introuvable("Culture")
    return r


@router.patch("/cultures/{cid}")
def modifier_culture(cid: int, payload: CultureUpdate, ctx: Ctx = Depends(ECRIRE)):
    svc = AgricultureService(ctx)
    if svc.modifier_culture(cid, payload) is None:
        raise introuvable("Culture")
    return svc.detail_culture(cid)


@router.post("/cultures/{cid}/operations", status_code=201)
def ajouter_operation(cid: int, payload: OperationIn, ctx: Ctx = Depends(ECRIRE)):
    svc = AgricultureService(ctx)
    svc.ajouter_operation(cid, payload)
    return svc.detail_culture(cid)


@router.delete("/operations/{oid}", status_code=204)
def supprimer_operation(oid: int, ctx: Ctx = Depends(ECRIRE)):
    if not AgricultureService(ctx).supprimer_operation(oid):
        raise introuvable("Opération")


@router.post("/cultures/{cid}/recoltes", status_code=201)
def ajouter_recolte(cid: int, payload: RecolteIn, ctx: Ctx = Depends(ECRIRE)):
    svc = AgricultureService(ctx)
    svc.ajouter_recolte(cid, payload)
    return svc.detail_culture(cid)


@router.delete("/recoltes/{rid}", status_code=204)
def supprimer_recolte(rid: int, ctx: Ctx = Depends(ECRIRE)):
    if not AgricultureService(ctx).supprimer_recolte(rid):
        raise introuvable("Récolte")


@router.get("/lots/{lot}/tracabilite")
def tracabilite(lot: str, ctx: Ctx = Depends(LIRE)):
    r = AgricultureService(ctx).tracabilite(lot)
    if r is None:
        raise introuvable("Lot")
    return r
