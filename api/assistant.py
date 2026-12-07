from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from core.dependencies import Ctx, get_ctx
from services.ia import fournisseur as llm
from services.ia.assistant import Assistant

router = APIRouter()


class Message(BaseModel):
    role: str
    content: str = Field(max_length=500)


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    historique: list[Message] = Field(default_factory=list, max_length=6)


@router.post("")
def poser(payload: Question, ctx: Ctx = Depends(get_ctx)):
    try:
        return Assistant(ctx).repondre(payload.question, [m.model_dump() for m in payload.historique])
    except llm.IAIndisponible as exc:
        raise HTTPException(503, str(exc)) from exc
