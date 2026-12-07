from datetime import datetime, timezone

from sqlalchemy import DateTime
from sqlalchemy.orm import Mapped, mapped_column


def maintenant() -> datetime:
    return datetime.now(timezone.utc)


class Horodatage:
    """Mixin created_at / updated_at (UTC)."""
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant, onupdate=maintenant, nullable=False)
