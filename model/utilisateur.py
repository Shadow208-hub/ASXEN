from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.database import Base
from ._commun import Horodatage, maintenant
from .role import Role


class Utilisateur(Horodatage, Base):
    __tablename__ = "utilisateurs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    entreprise_id: Mapped[int] = mapped_column(ForeignKey("entreprises.id", ondelete="CASCADE"), nullable=False, index=True)
    nom: Mapped[str] = mapped_column(String(100), nullable=False)
    prenom: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    telephone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    password_hasher: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[Role] = mapped_column(Enum(Role, name="role_utilisateur"), default=Role.EMPLOYEE, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_login: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # --- sécurité (toutes NULLables : la migration légère les ajoute sur une base existante ; NULL = valeur par défaut) ---
    echecs_connexion: Mapped[int | None] = mapped_column(Integer, nullable=True, default=0)
    verrouille_jusqua: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    version_session: Mapped[int | None] = mapped_column(Integer, nullable=True, default=0)       # incrémentée → tous les jetons émis avant deviennent invalides
    mdp_change_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    totp_actif: Mapped[bool | None] = mapped_column(Boolean, nullable=True, default=False)
    totp_secret: Mapped[str | None] = mapped_column(String(255), nullable=True)                  # chiffré (Fernet), jamais en clair
    totp_dernier_pas: Mapped[int | None] = mapped_column(Integer, nullable=True)                 # anti-rejeu d'un même code
    codes_secours: Mapped[str | None] = mapped_column(Text, nullable=True)                       # JSON : empreintes HMAC des codes de secours restants

    entreprise: Mapped["Entreprise"] = relationship(back_populates="utilisateurs")  # noqa: F821

    @property
    def nom_complet(self) -> str:
        return f"{self.prenom} {self.nom}".strip()

    def update_login(self) -> None:
        self.last_login = maintenant()
