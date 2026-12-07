"""Tables techniques : compteurs de numérotation, usage mensuel, cache IA, taux de change, journal."""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base
from ._commun import maintenant


class Sequence(Base):
    __tablename__ = "sequences"
    __table_args__ = (UniqueConstraint("entreprise_id", "cle", name="uq_sequence"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    entreprise_id: Mapped[int] = mapped_column(ForeignKey("entreprises.id", ondelete="CASCADE"), nullable=False)
    cle: Mapped[str] = mapped_column(String(40), nullable=False)           # ex. facture-2026
    valeur: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class UsageMensuel(Base):
    """Consommation mensuelle (quotas du plan + suivi des tokens IA économisés grâce à l'OCR local)."""
    __tablename__ = "usages_mensuels"
    __table_args__ = (UniqueConstraint("entreprise_id", "periode", name="uq_usage"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    entreprise_id: Mapped[int] = mapped_column(ForeignKey("entreprises.id", ondelete="CASCADE"), nullable=False, index=True)
    periode: Mapped[str] = mapped_column(String(7), nullable=False)        # YYYY-MM
    pieces: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ocr_documents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ocr_pages: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ocr_sans_ia: Mapped[int] = mapped_column(Integer, nullable=False, default=0)     # documents résolus 100 % localement
    ia_appels: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ia_tokens_entree: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ia_tokens_sortie: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ia_tokens_evites: Mapped[int] = mapped_column(Integer, nullable=False, default=0)   # estimation
    ia_cache_hits: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    assistant_local: Mapped[int] = mapped_column(Integer, nullable=False, default=0)   # questions résolues sans modèle


class CacheIA(Base):
    __tablename__ = "cache_ia"
    __table_args__ = (UniqueConstraint("entreprise_id", "cle", name="uq_cache_ia"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    entreprise_id: Mapped[int] = mapped_column(ForeignKey("entreprises.id", ondelete="CASCADE"), nullable=False)
    cle: Mapped[str] = mapped_column(String(64), nullable=False)
    reponse: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant, nullable=False)


class TauxChange(Base):
    __tablename__ = "taux_change"
    devise: Mapped[str] = mapped_column(String(3), primary_key=True)
    taux_par_eur: Mapped[Decimal] = mapped_column(Numeric(20, 8), nullable=False)      # 1 EUR = X devise
    source: Mapped[str] = mapped_column(String(20), nullable=False, default="fallback")  # bce | fixe | fallback
    maj_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant, nullable=False)


class Journal(Base):
    __tablename__ = "journal"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    entreprise_id: Mapped[int] = mapped_column(ForeignKey("entreprises.id", ondelete="CASCADE"), nullable=False, index=True)
    utilisateur_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id", ondelete="SET NULL"), nullable=True)
    action: Mapped[str] = mapped_column(String(60), nullable=False)
    entite: Mapped[str | None] = mapped_column(String(40), nullable=True)
    entite_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    detail: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant, nullable=False)
