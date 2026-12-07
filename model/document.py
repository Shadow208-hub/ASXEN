from datetime import datetime
from enum import Enum

from sqlalchemy import JSON, Boolean, DateTime, Enum as SAEnum, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base
from ._commun import maintenant


class Typedoc(str, Enum):
    FACTURE_FOURNISSEUR = "facture_fournisseur"
    TICKET = "ticket"
    DEVIS = "devis"
    IMPORT = "import"
    AUTRES = "autres"


class TypeFormat(str, Enum):
    PDF = "pdf"
    PNG = "png"
    JPG = "jpg"
    JPEG = "jpeg"
    WEBP = "webp"
    XLSX = "xlsx"
    XLSM = "xlsm"
    CSV = "csv"
    AUTRE = "autre"


class Document(Base):
    """Fichier téléversé + résultat de l'analyse locale (OCR + extraction), mis en cache par empreinte SHA-256."""
    __tablename__ = "documents"
    __table_args__ = (UniqueConstraint("entreprise_id", "hash_sha256", name="uq_document_hash"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    entreprise_id: Mapped[int] = mapped_column(ForeignKey("entreprises.id", ondelete="CASCADE"), nullable=False, index=True)
    utilisateur_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id", ondelete="SET NULL"), nullable=True)
    nom: Mapped[str] = mapped_column(String(255), nullable=False)
    type_document: Mapped[Typedoc] = mapped_column(SAEnum(Typedoc, name="type_document"), default=Typedoc.AUTRES, nullable=False)
    format: Mapped[TypeFormat] = mapped_column(SAEnum(TypeFormat, name="format_document"), default=TypeFormat.AUTRE, nullable=False)
    chemin_fichier: Mapped[str] = mapped_column(String(500), nullable=False)
    taille: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    hash_sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    texte_ocr: Mapped[str | None] = mapped_column(Text, nullable=True)
    moteur_ocr: Mapped[str | None] = mapped_column(String(30), nullable=True)
    pages: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    confiance: Mapped[float | None] = mapped_column(Float, nullable=True)
    donnees_extraites: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    ia_utilisee: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    tokens_ia: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    statut_traitement: Mapped[str] = mapped_column(String(15), nullable=False, default="en_attente")   # en_attente | traite | erreur
    erreur: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant, nullable=False)
