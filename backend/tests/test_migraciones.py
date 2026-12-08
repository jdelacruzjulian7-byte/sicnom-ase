import tempfile
from datetime import datetime

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text

from app.migraciones import RAIZ, migrar


def _motor():
    return create_engine(f"sqlite:///{tempfile.mkdtemp()}/m.db")


def _version(motor):
    with motor.connect() as c:
        return c.execute(text("select version_num from alembic_version")).scalar()


def _hasta(motor, revision):
    cfg = Config()
    cfg.set_main_option("script_location", str(RAIZ))
    with motor.begin() as c:
        cfg.attributes["connection"] = c
        command.upgrade(cfg, revision)


def test_base_nueva_llega_a_la_ultima_version():
    motor = _motor()
    migrar(motor)
    tablas = set(inspect(motor).get_table_names())
    assert {"municipios", "cfdis", "validaciones_sat", "empleados", "proveedores", "cruces", "alertas", "xml_rechazados",
            "bitacora", "reportes_generados", "intentos_login", "usuarios"} <= tablas
    assert _version(motor) == "0005"
    migrar(motor)  # repetirla no hace nada ni falla
    assert _version(motor) == "0005"


def test_base_anterior_a_alembic_conserva_sus_datos():
    """Una base creada antes de usar Alembic (sin tabla alembic_version) se actualiza sin perder información."""
    motor = _motor()
    _hasta(motor, "0001")
    with motor.begin() as c:
        c.execute(text("drop table alembic_version"))
        c.execute(text("insert into municipios (id, nombre, rfc) values (1, 'Chilpancingo', 'MCH850101AB1')"))
        c.execute(text("insert into cargas (id, municipio_id, tipo, creada_en, total_archivos, procesados, duplicados, con_error, estado) "
                       "values (1, 1, 'nomina', '2026-08-01 10:00:00', 1, 1, 0, 0, 'recibida')"))
        c.execute(text("insert into cfdis (id, carga_id, municipio_id, tipo, uuid, version, tipo_comprobante, fecha, subtotal, total, "
                       "rfc_emisor, rfc_receptor, fecha_final_pago, estatus_sat, xml) values (1, 1, 1, 'nomina', 'U-1', '4.0', 'N', "
                       "'2026-08-15 10:00:00', 100, 100, 'MCH850101AB1', 'PELJ850101AB1', '2026-08-15', 'Vigente', '<x/>')"))
    migrar(motor)
    assert _version(motor) == "0005"
    with motor.connect() as c:
        assert c.execute(text("select nombre, estatus, clave_inegi, region from municipios")).one() == ("Chilpancingo", "activo", None, None)
        assert c.execute(text("select periodo from cfdis where id = 1")).scalar() == "2026-08"   # se calculó para lo ya cargado
        assert c.execute(text("select estatus_sat from cfdis")).scalar() == "Vigente"


def test_modelos_y_migraciones_coinciden():
    """Si alguien cambia un modelo sin crear su migración, esta prueba falla (solo en PostgreSQL, el motor real)."""
    from app.database import Base, engine
    if engine.dialect.name != "postgresql":
        pytest.skip("la comparación de esquemas se verifica contra PostgreSQL")
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext
    migrar()
    with engine.connect() as c:
        assert compare_metadata(MigrationContext.configure(c), Base.metadata) == []
