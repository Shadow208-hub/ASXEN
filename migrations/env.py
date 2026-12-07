"""Environnement Alembic : mêmes modèles et même base que l'application (DATABASE_URL, sinon SQLite dans DATA_DIR)."""
from alembic import context
from sqlalchemy import engine_from_config, pool

import models  # noqa: F401 — enregistre toutes les tables dans Base.metadata
from core.Config import settings
from core.database import Base

config = context.config
if config.config_file_name is not None:
    from logging.config import fileConfig
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata
URL = config.get_main_option("sqlalchemy.url") or settings.DATABASE_URL         # les tests passent leur propre base via sqlalchemy.url


def _options() -> dict:
    return dict(compare_type=True, render_as_batch=URL.startswith("sqlite"))      # SQLite ne sait pas modifier une colonne : mode « batch »


def run_migrations_offline() -> None:
    context.configure(url=URL, target_metadata=target_metadata, literal_binds=True, dialect_opts={"paramstyle": "named"}, **_options())
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    moteur = engine_from_config({"sqlalchemy.url": URL}, prefix="sqlalchemy.", poolclass=pool.NullPool)
    with moteur.connect() as cx:
        context.configure(connection=cx, target_metadata=target_metadata, **_options())
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
