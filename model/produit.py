from decimal import Decimal
from enum import Enum

from sqlalchemy import Boolean, Enum as SAEnum, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base
from ._commun import Horodatage


class Typeproduit(str, Enum):
    PRODUIT = "produit"
    SERVICE = "service"


class Produit(Horodatage, Base):
    __tablename__ = "produits"
    __table_args__ = (UniqueConstraint("entreprise_id", "reference", name="uq_produit_reference"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    entreprise_id: Mapped[int] = mapped_column(ForeignKey("entreprises.id", ondelete="CASCADE"), nullable=False, index=True)
    nom: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    reference: Mapped[str | None] = mapped_column(String(100), nullable=True)
    code_barres: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    categorie: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    type_produit: Mapped[Typeproduit] = mapped_column(SAEnum(Typeproduit, name="type_produit"), default=Typeproduit.PRODUIT, nullable=False)
    prix_vente: Mapped[Decimal] = mapped_column(Numeric(16, 4), nullable=False, default=Decimal("0"))   # HT
    prix_achat: Mapped[Decimal] = mapped_column(Numeric(16, 4), nullable=False, default=Decimal("0"))
    tva: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)                          # None → TVA par défaut de l'entreprise
    unite: Mapped[str | None] = mapped_column(String(30), nullable=True)
    suivi_stock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    stock: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False, default=Decimal("0"))
    seuil_alerte: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False, default=Decimal("0"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    @property
    def stock_bas(self) -> bool:
        return bool(self.suivi_stock and self.seuil_alerte and self.stock <= self.seuil_alerte)
