"""Migraciones de base de datos con Alembic (se aplican al arrancar la aplicación)."""
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import text

from .database import engine as engine_app

RAIZ = Path(__file__).resolve().parent.parent / "migrations"


def migrar(engine=None) -> None:
    """Lleva la base de datos a la última versión. Es seguro llamarla muchas veces.

    Las bases creadas antes de usar Alembic (con create_all) también funcionan: la migración
    base solo crea las tablas que falten."""
    engine = engine or engine_app
    cfg = Config()
    cfg.set_main_option("script_location", str(RAIZ))
    with engine.begin() as conexion:
        if conexion.dialect.name == "postgresql":
            # Si arrancan varios procesos a la vez, solo uno migra; los demás esperan.
            conexion.execute(text("SELECT pg_advisory_xact_lock(727274)"))
        cfg.attributes["connection"] = conexion
        command.upgrade(cfg, "head")
