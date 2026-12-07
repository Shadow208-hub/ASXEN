from fastapi import APIRouter, Depends

from core.dependencies import Ctx, get_ctx
from services.dashboard_service import DashboardService

router = APIRouter()


@router.get("")
def tableau_de_bord(ctx: Ctx = Depends(get_ctx)):
    return DashboardService(ctx).resume()
