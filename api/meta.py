"""Données publiques utiles avant connexion : pays, devises, plans (tarifs adaptés au pays), taux de change."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from core.Config import settings
from core.database import get_db
from core.money import DEVISES, decimales
from core.pays import defauts_pays, tous_les_pays
from services.billing import plans
from services.fx_service import FxService

router = APIRouter()


@router.get("/meta")
def meta(pays: str | None = None, devise: str | None = None, db: Session = Depends(get_db)):
    pays = (pays or "FR").upper()
    defauts = defauts_pays(pays)
    devise = (devise or defauts["devise"]).upper()
    fx = FxService(db)
    try:
        catalogue = plans.catalogue(pays, devise, fx.convertisseur_eur())
    except ValueError:
        devise, catalogue = "EUR", plans.catalogue(pays, "EUR", fx.convertisseur_eur())
    return {"app": settings.APP_NAME, "version": settings.VERSION, "devise_base": settings.BASE_CURRENCY, "pays": tous_les_pays(), "defauts": defauts,
            "devises": [{"code": c, "decimales": decimales(c)} for c in DEVISES], "devise": devise, "plans": catalogue, "langues": ["fr", "en", "es", "pt"],
            "ia_activee": settings.ia_activee, "whatsapp_api": settings.whatsapp_active}


@router.get("/meta/taux")
def taux(base: str = "EUR", db: Session = Depends(get_db)):
    fx = FxService(db)
    base = base.upper()
    try:
        return {"base": base, "taux": {c: float(fx.taux(base, c)) for c in DEVISES}, "maj": fx.derniere_maj()}
    except ValueError as exc:
        from fastapi import HTTPException
        raise HTTPException(422, str(exc)) from exc
