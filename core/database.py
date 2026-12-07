"""Moteur SQLAlchemy (SQLite par défaut, PostgreSQL en production)."""
import warnings

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from core.Config import settings

# SQLite stocke les Numeric en flottant : les montants sont arrondis à la devise avant écriture.
warnings.filterwarnings("ignore", message=".*Decimal objects natively.*")

DATABASE_URL = settings.DATABASE_URL
EST_SQLITE = DATABASE_URL.startswith("sqlite")
connect_args = {"check_same_thread": False, "timeout": 30} if EST_SQLITE else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)

if EST_SQLITE:
    @event.listens_for(engine, "connect")
    def _pragmas(dbapi_connection, _):
        cur = dbapi_connection.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA synchronous=NORMAL")
        cur.close()

SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


# Alias conservés pour compatibilité avec les anciens fichiers.
moteur = engine
Localsession = SessionLocal


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    import models  # noqa: F401 — enregistre toutes les tables
    from core.migrations import ajouter_colonnes_manquantes
    Base.metadata.create_all(bind=engine)
    ajouter_colonnes_manquantes(engine, Base)
