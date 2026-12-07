from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base
from ._commun import maintenant


class ModuleEntreprise(Base):
    """Module sectoriel activé (ou désactivé : les données sont conservées) pour une entreprise."""
    __tablename__ = "modules_entreprise"
    __table_args__ = (UniqueConstraint("entreprise_id", "code", name="uq_module_entreprise"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    entreprise_id: Mapped[int] = mapped_column(ForeignKey("entreprises.id", ondelete="CASCADE"), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(30), nullable=False)
    actif: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    active_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant, nullable=False)
