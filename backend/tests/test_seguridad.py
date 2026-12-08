import io
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import delete, update

from .helpers import cfdi_xml

CLAVE = "ClaveSegura123"


def H(t):
    return {"Authorization": f"Bearer {t}"}


@pytest.fixture(scope="module")
def c():
    from app.main import app
    import app.api as api_mod
    api_mod._encolar_validacion = lambda carga_id: False
    with TestClient(app) as cli:
        yield cli


@pytest.fixture(scope="module")
def admin(c):
    return c.post("/api/auth/login", json={"email": "admin@prueba.mx", "password": CLAVE}).json()["token"]


@pytest.fixture(autouse=True)
def sin_intentos_previos():
    """Los intentos fallidos de otras pruebas no deben afectar los límites que se prueban aquí."""
    from app.database import SessionLocal
    from app.models import IntentoLogin
    with SessionLocal() as db:
        db.execute(delete(IntentoLogin))
        db.commit()
    yield


def _login(c, email, password):
    return c.post("/api/auth/login", json={"email": email, "password": password})


def test_cabeceras_de_seguridad(c, admin):
    for ruta, h in (("/health", {}), ("/api/municipios", H(admin))):
        r = c.get(ruta, headers=h)
        assert r.headers["x-content-type-options"] == "nosniff" and r.headers["x-frame-options"] == "DENY"
        assert r.headers["referrer-policy"] == "no-referrer"
    assert c.get("/api/municipios", headers=H(admin)).headers["cache-control"] == "no-store"


def test_bloqueo_por_intentos_fallidos(c, admin):
    c.post("/api/usuarios", headers=H(admin), json={"nombre": "Prueba Bloqueo", "email": "bloqueo@seg.mx", "rol": "auditor", "password": CLAVE})
    for _ in range(5):
        assert _login(c, "bloqueo@seg.mx", "mala").status_code == 401
    r = _login(c, "bloqueo@seg.mx", CLAVE)            # aun con la contraseña correcta
    assert r.status_code == 429 and "Retry-After" in r.headers and "minutos" in r.json()["detail"]
    assert _login(c, "admin@prueba.mx", CLAVE).status_code == 200   # otro correo desde la misma IP no se bloquea

    # pasada la ventana de espera vuelve a funcionar y el contador se reinicia con un acceso correcto
    from app.database import SessionLocal
    from app.models import IntentoLogin
    with SessionLocal() as db:
        db.execute(update(IntentoLogin).values(creado_en=IntentoLogin.creado_en - timedelta(minutes=30)))
        db.commit()
    assert _login(c, "bloqueo@seg.mx", CLAVE).status_code == 200
    assert _login(c, "bloqueo@seg.mx", "mala").status_code == 401


def test_bloqueo_por_ip(c, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "login_max_por_ip", 3)
    for i in range(3):
        assert _login(c, f"nadie{i}@seg.mx", "x").status_code == 401
    assert _login(c, "otro@seg.mx", "x").status_code == 429


def test_longitudes_maximas(c, admin):
    assert c.post("/api/auth/login", json={"email": "a" * 300, "password": "x"}).status_code == 422
    assert c.post("/api/auth/login", json={"email": "a@b.mx", "password": "x" * 300}).status_code == 422
    r = c.post("/api/usuarios", headers=H(admin), json={"nombre": "X", "email": "largo@seg.mx", "rol": "auditor", "password": "x" * 129})
    assert r.status_code == 422


def test_limites_de_carga(c, admin, monkeypatch):
    from app.config import settings
    mid = next(m["id"] for m in c.get("/api/municipios", headers=H(admin)).json() if m["nombre"] == "Tecoanapa")
    datos = {"municipio_id": mid, "tipo": "nomina"}
    monkeypatch.setattr(settings, "max_archivos_carga", 2)
    r = c.post("/api/cargas", headers=H(admin), data=datos, files=[("archivos", (f"{i}.xml", b"<x/>")) for i in range(3)])
    assert r.status_code == 413
    monkeypatch.setattr(settings, "max_archivos_carga", 1000)
    monkeypatch.setattr(settings, "max_xml_bytes", 100)
    r = c.post("/api/cargas", headers=H(admin), data=datos, files=[("archivos", ("g.xml", cfdi_xml("C0000001-0000-4000-8000-000000000000")))])
    assert r.status_code == 201 and r.json()["procesados"] == 0 and "pesa más de" in r.json()["errores"][0]["motivo"]
    monkeypatch.setattr(settings, "max_xml_bytes", 2_000_000)
    monkeypatch.setattr(settings, "max_carga_bytes", 300)
    r = c.post("/api/cargas", headers=H(admin), data=datos, files=[("archivos", (f"{i}.xml", cfdi_xml(f"C000000{i}-0000-4000-8000-000000000000"))) for i in range(3)])
    assert r.status_code == 413


def test_xml_malicioso_no_se_procesa():
    from app.cfdi_parser import CfdiError, parse_cfdi
    bomba = b'<?xml version="1.0"?><!DOCTYPE l [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;&a;&a;">]><cfdi:Comprobante>&b;</cfdi:Comprobante>'
    xxe = b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]><Comprobante>&e;</Comprobante>'
    for payload in (bomba, xxe):
        with pytest.raises(CfdiError):
            parse_cfdi(payload)


def test_busquedas_no_permiten_inyeccion_sql(c, admin):
    for ruta in ("/api/padron/empleados?q=' OR 1=1 --", "/api/padron/proveedores?q=%27%3B%20DROP%20TABLE%20cfdis%3B--",
                 "/api/cfdis?q=' OR '1'='1", "/api/cruces?q=' OR 1=1 --"):
        r = c.get(ruta, headers=H(admin))
        assert r.status_code == 200
        cuerpo = r.json()
        assert (cuerpo["total"] if isinstance(cuerpo, dict) else len(cuerpo)) == 0
    assert c.get("/api/cfdis", headers=H(admin)).status_code == 200  # la tabla sigue ahí


def test_formulas_en_excel_se_guardan_como_texto(c, admin):
    mid = next(m["id"] for m in c.get("/api/municipios", headers=H(admin)).json() if m["nombre"] == "Zitlala")
    r = c.post("/api/cargas", headers=H(admin), data={"municipio_id": mid, "tipo": "proveedor"}, files=[(
        "archivos", ("f.xml", cfdi_xml("D0000001-0000-4000-8000-000000000000", tipo="proveedor",
                                       nombre_emisor="=HYPERLINK('http://x','clic')", concepto="=1+1")))])
    assert r.json()["procesados"] == 1
    rep = c.post("/api/reportes", headers=H(admin), json={"tipo": "municipio", "formato": "xlsx", "municipio_id": mid}).json()
    wb = load_workbook(io.BytesIO(c.get(f"/api/reportes/{rep['id']}/descargar", headers=H(admin)).content))
    celdas = [cell for fila in wb["Comprobantes"].iter_rows(min_row=2) for cell in fila if isinstance(cell.value, str) and cell.value.startswith("=")]
    assert len(celdas) == 2 and all(cell.data_type == "s" for cell in celdas)


def test_configuracion_de_produccion(monkeypatch):
    from app.config import settings
    from app.seed import CLAVE_EJEMPLO, PASSWORD_EJEMPLO, verificar_configuracion
    monkeypatch.setattr(settings, "secret_key", CLAVE_EJEMPLO)
    monkeypatch.setattr(settings, "admin_password", PASSWORD_EJEMPLO)
    monkeypatch.setattr(settings, "https", False)
    assert len(verificar_configuracion(hay_usuarios=False)) == 3
    monkeypatch.setattr(settings, "secret_key", "x" * 40)
    monkeypatch.setattr(settings, "admin_password", "UnaClaveMuyLarga-987")
    monkeypatch.setattr(settings, "https", True)
    assert verificar_configuracion(hay_usuarios=False) == []
    assert verificar_configuracion(hay_usuarios=True) == []
