"""Messages WhatsApp envoyés via l'API officielle (suivi des statuts renvoyés par Meta)."""
from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base
from ._commun import Horodatage

# accepte : pris en charge par l'API · envoye : parti vers WhatsApp · remis : reçu sur le téléphone · lu : ouvert · echec : refusé ou non remis
STATUTS = ("accepte", "envoye", "remis", "lu", "echec")
RANG = {s: i for i, s in enumerate(STATUTS)}


class MessageWhatsApp(Horodatage, Base):
    __tablename__ = "messages_whatsapp"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    entreprise_id: Mapped[int] = mapped_column(ForeignKey("entreprises.id", ondelete="CASCADE"), nullable=False, index=True)
    piece_id: Mapped[int | None] = mapped_column(ForeignKey("pieces.id", ondelete="SET NULL"), nullable=True, index=True)
    utilisateur_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id", ondelete="SET NULL"), nullable=True)
    destinataire: Mapped[str] = mapped_column(String(20), nullable=False)               # format international, chiffres seuls
    genre: Mapped[str] = mapped_column(String(10), nullable=False, default="envoi")     # envoi | relance
    mode: Mapped[str] = mapped_column(String(10), nullable=False, default="texte")      # modele | texte
    wamid: Mapped[str | None] = mapped_column(String(160), nullable=True, unique=True, index=True)
    statut: Mapped[str] = mapped_column(String(10), nullable=False, default="accepte")
    erreur: Mapped[str | None] = mapped_column(String(255), nullable=True)
