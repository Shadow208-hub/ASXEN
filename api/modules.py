from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from core.dependencies import Ctx, acces, get_ctx
from services import module_service

router = APIRouter()


class SecteurIn(BaseModel):
    secteur: str = Field(min_length=2, max_length=30)
    activer_recommande: bool = True


@router.get("")
def lister(ctx: Ctx = Depends(get_ctx)):
    return module_service.catalogue(ctx)


@router.put("/secteur")
def definir_secteur(payload: SecteurIn, ctx: Ctx = Depends(acces("modules.gerer"))):
    active = module_service.definir_secteur(ctx, payload.secteur, payload.activer_recommande)
    ctx.db.commit()
    return {**module_service.catalogue(ctx), "active": active}


@router.put("/{code}", status_code=200)
def activer(code: str, ctx: Ctx = Depends(acces("modules.gerer"))):
    module_service.activer(ctx, code)
    ctx.db.commit()
    return module_service.catalogue(ctx)


@router.delete("/{code}", status_code=200)
def desactiver(code: str, ctx: Ctx = Depends(acces("modules.gerer"))):
    module_service.desactiver(ctx, code)
    ctx.db.commit()
    return module_service.catalogue(ctx)
