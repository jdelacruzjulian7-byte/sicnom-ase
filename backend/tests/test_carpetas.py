"""Carga de carpetas grandes: la interfaz manda varios envíos pequeños que se suman en una sola carga."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from .helpers import cfdi_xml

CLAVE = "ClaveSegura123"


def H(t):
    return {"Authorization": f"Bearer {t}"}


def u(n):
    return f"F{n:07d}-0000-4000-8000-0000000000AA"


@pytest.fixture(scope="module")
def c():
    from app.main import app
    import app.api as api_mod
    api_mod._encolar_validacion = lambda carga_id: False
    with TestClient(app) as cli:
        yield cli


@pytest.fixture(scope="module")
def tok(c):
    admin = c.post("/api/auth/login", json={"email": "admin@prueba.mx", "password": CLAVE}).json()["token"]
    c.post("/api/usuarios", headers=H(admin), json={"nombre": "Carlos Carpeta", "email": "carpeta@c.mx", "rol": "auditor", "password": CLAVE})
    return {"admin": admin, "aud": c.post("/api/auth/login", json={"email": "carpeta@c.mx", "password": CLAVE}).json()["token"]}


def mid(c, tok, nombre):
    return next(m["id"] for m in c.get("/api/municipios", headers=H(tok["admin"])).json() if m["nombre"] == nombre)


def enviar(c, token, municipio, tipo, xmls, **extra):
    return c.post("/api/cargas", headers=H(token), data={"municipio_id": municipio, "tipo": tipo, **{k: str(v).lower() if isinstance(v, bool) else v for k, v in extra.items()}},
                  files=[("archivos", (f"{i}.xml", x)) for i, x in enumerate(xmls)])


def test_carpeta_en_varios_envios_es_una_sola_carga(c, tok):
    m = mid(c, tok, "Cuajinicuilapa")
    nomina = lambda a, b: [cfdi_xml(u(i), rfc_receptor=f"CARP8001{i % 90:02d}AB1") for i in range(a, b)]
    # envío 1: crea la carga (sigue en curso). Trae 40 válidos y 2 inválidos
    r1 = enviar(c, tok["aud"], m, "nomina", nomina(1, 41) + [b"<roto", b"<otra/>"], continua=True).json()
    assert r1["en_curso"] is True and r1["validacion_sat_en_cola"] is False
    assert (r1["total_archivos"], r1["procesados"], r1["con_error"]) == (42, 40, 2)
    # mientras la carga sigue en curso no se tocan padrones ni alertas ni bitácora
    assert c.get(f"/api/padron/empleados?municipio_id={m}", headers=H(tok["aud"])).json()["total"] == 0
    # envío 2: se suma a la misma carga; un UUID repetido de otro envío cuenta como duplicado
    r2 = enviar(c, tok["aud"], m, "nomina", nomina(41, 61) + nomina(1, 3), carga_id=r1["carga_id"], continua=True).json()
    assert r2["carga_id"] == r1["carga_id"] and (r2["total_archivos"], r2["procesados"], r2["duplicados"]) == (64, 60, 2)
    # último envío: ahora sí se actualiza todo
    r3 = enviar(c, tok["aud"], m, "nomina", nomina(61, 71), carga_id=r1["carga_id"], continua=False).json()
    assert r3["en_curso"] is False and (r3["total_archivos"], r3["procesados"], r3["duplicados"], r3["con_error"]) == (74, 70, 2, 2)
    assert r3["errores_total"] == 0
    assert c.get(f"/api/padron/empleados?municipio_id={m}", headers=H(tok["aud"])).json()["total"] > 0
    lotes = c.get(f"/api/cargas?municipio_id={m}", headers=H(tok["aud"])).json()
    assert lotes["total"] == 1 and lotes["items"][0]["procesados"] == 70                    # una sola carga en el historial
    assert c.get(f"/api/rechazados?carga_id={r1['carga_id']}&causa=estructura", headers=H(tok["admin"])).json()["total"] == 2
    bit = [b for b in c.get("/api/bitacora?modulo=carga y validación&limit=100", headers=H(tok["admin"])).json()["items"] if f"#{r1['carga_id']} " in (b["detalle"] or "")]
    assert len(bit) == 1 and "74 archivos" in bit[0]["detalle"]                              # un solo renglón de bitácora


def test_carga_existente_debe_coincidir(c, tok):
    m1, m2 = mid(c, tok, "Cualác"), mid(c, tok, "Alpoyeca")
    carga = enviar(c, tok["aud"], m1, "nomina", [cfdi_xml(u(500))], continua=True).json()["carga_id"]
    assert enviar(c, tok["aud"], m2, "nomina", [cfdi_xml(u(501))], carga_id=carga).status_code == 409          # otro municipio
    assert enviar(c, tok["aud"], m1, "proveedor", [cfdi_xml(u(502), tipo="proveedor")], carga_id=carga).status_code == 409  # otro tipo
    assert enviar(c, tok["aud"], m1, "nomina", [cfdi_xml(u(503))], carga_id=999999).status_code == 404


def test_respuesta_limita_la_lista_de_errores(c, tok):
    m = mid(c, tok, "Atlixtac")
    r = enviar(c, tok["aud"], m, "nomina", [b"<x/>"] * 250).json()
    assert r["con_error"] == 250 and r["errores_total"] == 250 and len(r["errores"]) == 200
    assert c.get(f"/api/rechazados?carga_id={r['carga_id']}", headers=H(tok["admin"])).json()["total"] == 250   # todos quedan registrados


def test_un_envio_sigue_limitado_a_1000_archivos(c, tok):
    m = mid(c, tok, "Atlixtac")
    # Starlette corta en 1000 archivos por petición (400); la interfaz manda lotes de 200, así que el usuario nunca lo ve
    assert enviar(c, tok["aud"], m, "nomina", [b"<x/>"] * 1001).status_code in (400, 413)


def test_finalizar_cierra_una_carga_interrumpida(c, tok):
    m = mid(c, tok, "Copanatoyac")
    carga = enviar(c, tok["aud"], m, "nomina", [cfdi_xml(u(700 + i), rfc_receptor=f"FINA8001{i:02d}AB1") for i in range(5)], continua=True).json()["carga_id"]
    assert c.get(f"/api/padron/empleados?municipio_id={m}", headers=H(tok["aud"])).json()["total"] == 0      # aún sin procesar
    r = c.post(f"/api/cargas/{carga}/finalizar", headers=H(tok["aud"])).json()
    assert r["en_curso"] is False and r["procesados"] == 5
    assert c.get(f"/api/padron/empleados?municipio_id={m}", headers=H(tok["aud"])).json()["total"] == 5     # ya procesada
    assert c.post("/api/cargas/999999/finalizar", headers=H(tok["aud"])).status_code == 404
    consulta = c.post("/api/usuarios", headers=H(tok["admin"]), json={"nombre": "Solo Lectura", "email": "lee@c.mx", "rol": "consulta", "password": CLAVE})
    t_lee = c.post("/api/auth/login", json={"email": "lee@c.mx", "password": CLAVE}).json()["token"]
    assert c.post(f"/api/cargas/{carga}/finalizar", headers=H(t_lee)).status_code == 403
