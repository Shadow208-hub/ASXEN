"""Commandes clients et fournisseurs (noyau)."""
from fastapi import APIRouter, Depends, Query

from core.dependencies import Ctx, acces
from schemas.commande import CommandeIn, CommandeUpdate, FacturationIn, ReceptionIn
from services.commande_service import CommandeService
from ._outils import introuvable, liste

router = APIRouter()
f = lambda x: float(x) if x is not None else None


def _ligne(l) -> dict:
    return {"id": l.id, "produit_id": l.produit_id, "designation": l.designation, "quantite": f(l.quantite), "quantite_traitee": f(l.quantite_traitee), "unite": l.unite,
            "prix_unitaire": f(l.prix_unitaire), "remise_pct": f(l.remise_pct), "tva_taux": f(l.tva_taux), "total_ht": f(l.total_ht), "total_ttc": f(l.total_ttc)}


def _resume(c) -> dict:
    return {"id": c.id, "sens": c.sens, "numero": c.numero, "statut": c.statut, "client_id": c.client_id, "fournisseur_id": c.fournisseur_id, "tiers_nom": c.tiers_nom,
            "devise": c.devise, "taux_change": f(c.taux_change), "sous_total": f(c.sous_total), "total_tva": f(c.total_tva), "total": f(c.total), "date_commande": c.date_commande,
            "date_prevue": c.date_prevue, "entrepot_id": c.entrepot_id, "piece_id": c.piece_id,
            "reste_a_traiter": f(sum((l.quantite - l.quantite_traitee for l in c.lignes), 0))}


def _detail(c) -> dict:
    return {**_resume(c), "notes": c.notes, "lignes": [_ligne(l) for l in c.lignes]}


@router.get("")
def lister(sens: str | None = Query(None, pattern="^(client|fournisseur)$"), statut: str | None = None, q: str | None = None, limite: int = Query(50, ge=1, le=200),
           decalage: int = Query(0, ge=0), ctx: Ctx = Depends(acces("commandes.lire"))):
    items, total = CommandeService(ctx).lister(sens, statut, q, limite, decalage)
    return liste([_resume(c) for c in items], total)


@router.post("", status_code=201)
def creer(payload: CommandeIn, ctx: Ctx = Depends(acces("commandes.ecrire"))):
    return _detail(CommandeService(ctx).creer(payload))


@router.get("/{cid}")
def lire(cid: int, ctx: Ctx = Depends(acces("commandes.lire"))):
    c = CommandeService(ctx).get(cid)
    if c is None:
        raise introuvable("Commande")
    return _detail(c)


@router.patch("/{cid}")
def modifier(cid: int, payload: CommandeUpdate, ctx: Ctx = Depends(acces("commandes.ecrire"))):
    c = CommandeService(ctx).modifier(cid, payload)
    if c is None:
        raise introuvable("Commande")
    return _detail(c)


@router.delete("/{cid}", status_code=204)
def supprimer(cid: int, ctx: Ctx = Depends(acces("commandes.ecrire"))):
    if not CommandeService(ctx).supprimer_brouillon(cid):
        raise introuvable("Commande")


def _action(nom: str, cid: int, ctx: Ctx, *args) -> dict:
    c = getattr(CommandeService(ctx), nom)(cid, *args)
    if c is None:
        raise introuvable("Commande")
    return _detail(c)


@router.post("/{cid}/confirmer")
def confirmer(cid: int, ctx: Ctx = Depends(acces("commandes.ecrire"))):
    return _action("confirmer", cid, ctx)


@router.post("/{cid}/annuler")
def annuler(cid: int, ctx: Ctx = Depends(acces("commandes.ecrire"))):
    return _action("annuler", cid, ctx)


@router.post("/{cid}/recevoir")
def recevoir(cid: int, payload: ReceptionIn | None = None, ctx: Ctx = Depends(acces("commandes.ecrire"))):
    return _action("recevoir", cid, ctx, payload or ReceptionIn())


@router.post("/{cid}/facturer")
def facturer(cid: int, payload: FacturationIn | None = None, ctx: Ctx = Depends(acces("commandes.ecrire"))):
    return _action("facturer", cid, ctx, payload or FacturationIn())
