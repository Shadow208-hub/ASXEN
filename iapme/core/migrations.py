"""Migration légère : `create_all` crée les nouvelles tables mais n'ajoute pas les colonnes d'une table existante.
Cette routine ajoute les colonnes NULLables manquantes, ce qui suffit pour faire évoluer une base déjà en service
(SQLite ou PostgreSQL). Pour des changements plus lourds (renommage, contrainte, type), utilisez Alembic."""
import logging

from sqlalchemy import inspect, text
from sqlalchemy.schema import CreateColumn

log = logging.getLogger("iapme.migrations")


def ajouter_colonnes_manquantes(engine, base) -> list[str]:
    ajoutees: list[str] = []
    insp = inspect(engine)
    prep = engine.dialect.identifier_preparer
    with engine.begin() as cx:
        for table in base.metadata.sorted_tables:
            if not insp.has_table(table.name):
                continue
            existantes = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name in existantes:
                    continue
                if not col.nullable:
                    log.warning("Colonne %s.%s absente et non NULLable : migration manuelle requise.", table.name, col.name)
                    continue
                ddl = CreateColumn(col).compile(dialect=engine.dialect)
                cx.execute(text(f"ALTER TABLE {prep.quote(table.name)} ADD COLUMN {ddl}"))
                ajoutees.append(f"{table.name}.{col.name}")
    if ajoutees:
        log.info("Colonnes ajoutées : %s", ", ".join(ajoutees))
    return ajoutees
