from alembic import context
from sqlalchemy import create_engine

from app import models  # noqa: F401  (registra las tablas en Base.metadata)
from app.config import settings
from app.database import Base

target_metadata = Base.metadata


def run_migrations_online():
    # Si la aplicación ya abrió una conexión (migración al arrancar), se reutiliza.
    conexion = context.config.attributes.get("connection")
    if conexion is None:
        engine = create_engine(settings.database_url)
        with engine.connect() as conexion:
            _migrar(conexion)
    else:
        _migrar(conexion)


def _migrar(conexion):
    context.configure(connection=conexion, target_metadata=target_metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


run_migrations_online()
