"""Établissements et entrepôts (noyau)."""
from fastapi import APIRouter, Depends, Query

from core.dependencies import Ctx, acces
from schemas.site import EntrepotIn, EntrepotUpdate, EtablissementIn, EtablissementUpdate
from services.site_service import EntrepotService, EtablissementService
from ._outils import introuvable, liste

router_etablissements = APIRouter()
router_entrepots = APIRouter()
f = lambda x: float(x) if x is not None else None


def _etab(e) -> dict:
    return {"id": e.id, "nom": e.nom, "type_etablissement": e.type_etablissement, "adresse": e.adresse, "ville": e.ville, "telephone": e.telephone}


def _entrepot(e) -> dict:
    return {"id": e.id, "nom": e.nom, "etablissement_id": e.etablissement_id, "principal": e.principal, "adresse": e.adresse}


# --- établissements ---------------------------------------------------------
@router_etablissements.get("")
def lister_etablissements(ctx: Ctx = Depends(acces("sites.lire"))):
    items, total = EtablissementService(ctx.db, ctx.entreprise.id).lister(limite=200)
    return liste([_etab(e) for e in items], total)


@router_etablissements.post("", status_code=201)
def creer_etablissement(payload: EtablissementIn, ctx: Ctx = Depends(acces("sites.ecrire"))):
    svc = EtablissementService(ctx.db, ctx.entreprise.id)
    e = svc.creer(svc.verifier_type(payload.model_dump()))
    ctx.journaliser("etablissement.cree", "etablissement", e.id, e.nom)
    ctx.db.commit()
    return _etab(e)


@router_etablissements.patch("/{eid}")
def modifier_etablissement(eid: int, payload: EtablissementUpdate, ctx: Ctx = Depends(acces("sites.ecrire"))):
    svc = EtablissementService(ctx.db, ctx.entreprise.id)
    e = svc.modifier(eid, svc.verifier_type(payload.model_dump(exclude_unset=True)))
    if e is None:
        raise introuvable("Établissement")
    ctx.journaliser("etablissement.modifie", "etablissement", e.id, e.nom)
    ctx.db.commit()
    return _etab(e)


@router_etablissements.delete("/{eid}", status_code=204)
def supprimer_etablissement(eid: int, ctx: Ctx = Depends(acces("sites.ecrire"))):
    if not EtablissementService(ctx.db, ctx.entreprise.id).supprimer(eid):
        raise introuvable("Établissement")
    ctx.journaliser("etablissement.supprime", "etablissement", eid)
    ctx.db.commit()


# --- entrepôts ----------------------------------------------------------------
@router_entrepots.get("")
def lister_entrepots(ctx: Ctx = Depends(acces("sites.lire"))):
    lignes = EntrepotService(ctx.db, ctx.entreprise.id, ctx.entreprise.langue).lister_avec_totaux()
    noms = {e.id: e.nom for e in EtablissementService(ctx.db, ctx.entreprise.id).lister(limite=200)[0]}
    return liste([{**_entrepot(l["entrepot"]), "etablissement": noms.get(l["entrepot"].etablissement_id), "valeur_stock": f(l["valeur_stock"]), "nb_references": l["nb_references"]}
                  for l in lignes], len(lignes))


@router_entrepots.post("", status_code=201)
def creer_entrepot(payload: EntrepotIn, ctx: Ctx = Depends(acces("sites.ecrire"))):
    EtablissementService(ctx.db, ctx.entreprise.id).valider_rattachement(payload.etablissement_id)
    svc = EntrepotService(ctx.db, ctx.entreprise.id, ctx.entreprise.langue)
    svc.principal()
    svc.exiger_nom_libre(payload.nom)
    e = svc.creer(payload.model_dump())
    ctx.journaliser("entrepot.cree", "entrepot", e.id, e.nom)
    ctx.db.commit()
    return _entrepot(e)


@router_entrepots.patch("/{eid}")
def modifier_entrepot(eid: int, payload: EntrepotUpdate, ctx: Ctx = Depends(acces("sites.ecrire"))):
    champs = payload.model_dump(exclude_unset=True)
    EtablissementService(ctx.db, ctx.entreprise.id).valider_rattachement(champs.get("etablissement_id"))
    svc = EntrepotService(ctx.db, ctx.entreprise.id, ctx.entreprise.langue)
    if champs.get("nom"):
        svc.exiger_nom_libre(champs["nom"], sauf_id=eid)
    e = svc.modifier(eid, champs)
    if e is None:
        raise introuvable("Entrepôt")
    ctx.journaliser("entrepot.modifie", "entrepot", e.id, e.nom)
    ctx.db.commit()
    return _entrepot(e)


@router_entrepots.delete("/{eid}", status_code=204)
def supprimer_entrepot(eid: int, ctx: Ctx = Depends(acces("sites.ecrire"))):
    if not EntrepotService(ctx.db, ctx.entreprise.id, ctx.entreprise.langue).supprimer(eid):
        raise introuvable("Entrepôt")
    ctx.journaliser("entrepot.supprime", "entrepot", eid)
    ctx.db.commit()


@router_entrepots.get("/{eid}/stock")
def stock_entrepot(eid: int, q: str | None = None, limite: int = Query(200, ge=1, le=500), ctx: Ctx = Depends(acces("sites.lire"))):
    lignes = EntrepotService(ctx.db, ctx.entreprise.id, ctx.entreprise.langue).stock_de(eid, q, limite)
    return liste([{**l, "quantite": f(l["quantite"]), "seuil_alerte": f(l["seuil_alerte"])} for l in lignes], len(lignes))


@router_entrepots.get("/produit/{produit_id}")
def stock_du_produit(produit_id: int, ctx: Ctx = Depends(acces("sites.lire"))):
    return [{**l, "quantite": f(l["quantite"])} for l in EntrepotService(ctx.db, ctx.entreprise.id, ctx.entreprise.langue).stock_produit(produit_id)]
