from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, PlainSerializer

# Les montants sont sérialisés en nombres JSON (le front les formate avec Intl) ; la précision reste gérée en Decimal côté serveur.
Montant = Annotated[Decimal, PlainSerializer(lambda v: float(v), return_type=float, when_used="json")]


class SchemaBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)


__all__ = ["SchemaBase", "Montant", "date", "datetime", "Decimal"]
