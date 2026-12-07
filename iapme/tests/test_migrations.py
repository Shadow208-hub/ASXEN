"""Alembic : le socle crée exactement le schéma des modèles, reconnaît une base existante, et signale un modèle modifié sans migration."""
import sqlite3
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect

from core.database import Base

RACINE = Path(__file__).resolve().parents[1]


def _config(url: str) -> Config:
    cfg = Config(str(RACINE / "alembic.ini"))
    cfg.set_main_option("script_location", str(RACINE / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


def _differences(url: str):
    moteur = create_engine(url)
    with moteur.connect() as cx:
        return compare_metadata(MigrationContext.configure(cx, opts={"compare_type": True}), Base.metadata)


def test_base_vide_migree_identique_aux_modeles(tmp_path):
    url = f"sqlite:///{tmp_path}/neuve.db"
    command.upgrade(_config(url), "head")
    noms = set(inspect(create_engine(url)).get_table_names())
    assert {"entreprises", "utilisateurs", "pieces", "paiements_abonnement", "messages_whatsapp", "alembic_version"} <= noms
    assert noms - {"alembic_version"} == set(Base.metadata.tables)
    assert _differences(url) == [], "Les modèles ont changé sans migration : alembic revision --autogenerate -m \"…\""


def test_base_creee_par_l_application_est_reconnue(tmp_path):
    url = f"sqlite:///{tmp_path}/ancienne.db"
    import models  # noqa: F401
    Base.metadata.create_all(create_engine(url))                # ce que faisait l'application avant Alembic
    cx = sqlite3.connect(tmp_path / "ancienne.db")
    cx.execute("insert into entreprises (nom, email, pays, devise, langue, fuseau, tva_defaut, prefixe_facture, prefixe_devis, prefixe_avoir, delai_paiement_jours, stock_negatif, relances_auto, api_key, plan, is_active, created_at, updated_at) "
               "values ('Garde','g@x.fr','FR','EUR','fr','UTC',0,'F','D','A',30,0,0,'k','gratuit',1,'2026-01-01','2026-01-01')")
    cx.commit()
    cx.close()
    command.upgrade(_config(url), "head")                       # ne doit ni échouer (« table existe déjà ») ni toucher aux données
    cx = sqlite3.connect(tmp_path / "ancienne.db")
    assert cx.execute("select count(*) from entreprises").fetchone() == (1,)
    assert cx.execute("select version_num from alembic_version").fetchone() == ("0001",)
    cx.close()


def test_le_socle_ne_se_retrograde_pas(tmp_path):
    url = f"sqlite:///{tmp_path}/n.db"
    cfg = _config(url)
    command.upgrade(cfg, "head")
    with pytest.raises(RuntimeError, match="sauvegarde"):
        command.downgrade(cfg, "base")
