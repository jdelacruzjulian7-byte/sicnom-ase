from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.security import crear_token, decodificar_token, hash_password, verify_password
from app.seed import MUNICIPIOS_GUERRERO

XML = (Path(__file__).parent / "fixtures" / "nomina_ejemplo.xml").read_bytes()


def test_hash_y_verificacion():
    h = hash_password("MiClave123")
    assert verify_password("MiClave123", h)
    assert not verify_password("otra", h)
    assert h != hash_password("MiClave123")  # sal distinta cada vez


def test_token_ida_y_vuelta():
    datos = decodificar_token(crear_token(7, "auditor"))
    assert datos["sub"] == "7" and datos["rol"] == "auditor"


def test_catalogo_tiene_85_municipios_sin_repetir():
    assert len(MUNICIPIOS_GUERRERO) == 85
    assert len(set(MUNICIPIOS_GUERRERO)) == 85


@pytest.fixture(scope="module")
def cliente():
    from app.main import app
    import app.api as api_mod
    api_mod._encolar_validacion = lambda carga_id: False  # sin Redis en las pruebas
    with TestClient(app) as c:
        yield c


def _login(c, email, password):
    r = c.post("/api/auth/login", json={"email": email, "password": password})
    return r


def _h(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="module")
def admin(cliente):
    return _login(cliente, "admin@prueba.mx", "ClaveSegura123").json()["token"]


def test_sin_token_no_hay_acceso(cliente):
    assert cliente.get("/api/municipios").status_code == 401
    assert cliente.get("/api/usuarios").status_code == 401


def test_login_incorrecto(cliente):
    assert _login(cliente, "admin@prueba.mx", "mala").status_code == 401
    assert _login(cliente, "nadie@prueba.mx", "ClaveSegura123").status_code == 401


def test_admin_ve_85_municipios(cliente, admin):
    r = cliente.get("/api/municipios", headers=_h(admin))
    assert r.status_code == 200 and len(r.json()) == 85


def test_siembra_es_idempotente(cliente, admin):
    from app.database import SessionLocal
    from app.seed import sembrar_municipios
    with SessionLocal() as db:
        assert sembrar_municipios(db) == 0
    assert len(cliente.get("/api/municipios", headers=_h(admin)).json()) == 85


def test_roles(cliente, admin):
    r = cliente.post("/api/usuarios", headers=_h(admin), json={
        "nombre": "Ana Auditora", "email": "Ana@Prueba.mx", "rol": "auditor", "password": "OtraClave123"})
    assert r.status_code == 201 and r.json()["email"] == "ana@prueba.mx"
    assert cliente.post("/api/usuarios", headers=_h(admin), json={
        "nombre": "X", "email": "ana@prueba.mx", "rol": "auditor", "password": "OtraClave123"}).status_code == 409

    tok = _login(cliente, "ana@prueba.mx", "OtraClave123").json()["token"]
    assert cliente.get("/api/municipios", headers=_h(tok)).status_code == 200   # auditor puede consultar
    assert cliente.get("/api/usuarios", headers=_h(tok)).status_code == 403     # pero no administrar
    assert cliente.post("/api/municipios", headers=_h(tok), json={"nombre": "Nuevo"}).status_code == 403
    assert cliente.post("/api/riesgo/lista-69b", headers=_h(tok),
                        files={"archivo": ("l.csv", b"x")}).status_code == 403


def test_admin_no_puede_quitarse_el_rol(cliente, admin):
    yo = cliente.get("/api/auth/me", headers=_h(admin)).json()
    r = cliente.patch(f"/api/usuarios/{yo['id']}", headers=_h(admin), json={"activo": False})
    assert r.status_code == 400


def test_usuario_desactivado_pierde_acceso(cliente, admin):
    uid = next(u["id"] for u in cliente.get("/api/usuarios", headers=_h(admin)).json() if u["email"] == "ana@prueba.mx")
    tok = _login(cliente, "ana@prueba.mx", "OtraClave123").json()["token"]
    cliente.patch(f"/api/usuarios/{uid}", headers=_h(admin), json={"activo": False})
    assert cliente.get("/api/municipios", headers=_h(tok)).status_code == 401
    assert _login(cliente, "ana@prueba.mx", "OtraClave123").status_code == 401


def test_cambiar_password(cliente, admin):
    h = _h(admin)
    assert cliente.post("/api/auth/cambiar-password", headers=h, json={"actual": "mala", "nueva": "NuevaClave123"}).status_code == 400
    assert cliente.post("/api/auth/cambiar-password", headers=h, json={"actual": "ClaveSegura123", "nueva": "corta"}).status_code == 422
    assert cliente.post("/api/auth/cambiar-password", headers=h, json={"actual": "ClaveSegura123", "nueva": "NuevaClave123"}).status_code == 200
    assert _login(cliente, "admin@prueba.mx", "NuevaClave123").status_code == 200
    cliente.post("/api/auth/cambiar-password", headers=h, json={"actual": "NuevaClave123", "nueva": "ClaveSegura123"})


def test_flujo_completo_carga_y_riesgo(cliente, admin):
    h = _h(admin)
    mid = next(m["id"] for m in cliente.get("/api/municipios", headers=h).json() if m["nombre"] == "Chilpancingo de los Bravo")
    assert cliente.put(f"/api/municipios/{mid}", headers=h,
                       json={"nombre": "Chilpancingo de los Bravo", "rfc": "MCH850101AB1"}).status_code == 200
    assert cliente.put(f"/api/municipios/{mid}", headers=h,
                       json={"nombre": "Chilpancingo de los Bravo", "rfc": "123"}).status_code == 422
    r = cliente.post("/api/cargas", headers=h, data={"municipio_id": mid, "tipo": "nomina"},
                     files=[("archivos", ("a.xml", XML)), ("archivos", ("b.xml", XML)), ("archivos", ("c.xml", b"<x/>"))])
    assert r.status_code == 201
    j = r.json()
    assert (j["procesados"], j["duplicados"], j["con_error"]) == (1, 1, 1)
    assert cliente.post("/api/riesgo/analizar", headers=h).json()["analizados"] == 1
    assert cliente.get("/api/resumen", headers=h).json()["total_cfdis"] == 1
