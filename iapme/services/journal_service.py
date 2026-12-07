from sqlalchemy import select
from sqlalchemy.orm import Session

from models.systeme import Journal


def lister_journal(db: Session, entreprise_id: int, limite: int = 30) -> list[Journal]:
    return list(db.execute(select(Journal).where(Journal.entreprise_id == entreprise_id).order_by(Journal.id.desc()).limit(limite)).scalars())
