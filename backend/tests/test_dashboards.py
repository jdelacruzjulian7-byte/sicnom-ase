"""Los tres paneles de inicio: cada uno es exclusivo de su perfil y sus cifras coinciden con las del resto del sistema."""
import pytest
from fastapi.testclient import TestClient

from .helpers import cfdi_xml

CLAVE = "ClaveSegura123"
RUTAS = {"admin": "/api/dashboard/admin", "auditor": "/api/dashboard/auditor", "consulta": "/api/dashboard/director"}


def H(token):
    return {"Authorization": f"Bearer {token}"}


def u(n, inicial="A"):
    return f"{inicial}{n:07d}-0000-4000-8000-0000000000FF"


@pytest.fixture(scope="module")
def c():
    from app.config import settings
    from app.main import app
    import app.api as api_mod
    api_mod._encolar_validacion = lambda carga_id: False
    anterior = settings.sat_simulado
    settings.sat_simulado = True      # C = cancelado, D = no localizado, otra = vigente
    with TestClient(app) as cli:
        yield cli
    settings.sat_simulado = anterior


@pytest.fixture(scope="module")
def t(c):
    def login(email):
        r = c.post("/api/auth/login", json={"email": email, "password": CLAVE})
        assert r.status_code == 200, r.text
        return r.json()["token"]
    admin = login("admin@prueba.mx")
    for nombre, email, rol in (("Dora Dashboard", "dash.aud@d.mx", "auditor"), ("Dario Director", "dash.dir@d.mx", "consulta")):
        r = c.post("/api/usuarios", headers=H(admin), json={"nombre": nombre, "email": email, "rol": rol, "password": CLAVE})
        assert r.status_code in (201, 409)
    # El Director solo ve sus municipios: en la prueba se le asignan todos para comparar los totales generales.
    director = next(u for u in c.get("/api/usuarios", headers=H(admin)).json() if u["email"] == "dash.dir@d.mx")
    todos = [m["id"] for m in c.get("/api/municipios", headers=H(admin)).json()]
    assert c.patch(f"/api/usuarios/{director['id']}", headers=H(admin), json={"municipios_ids": todos}).status_code == 200
    return {"admin": admin, "auditor": login("dash.aud@d.mx"), "consulta": login("dash.dir@d.mx")}


@pytest.fixture(scope="module")
def datos(c, t):
    """Datos con casos para los tres paneles: un cancelado, un no localizado, un cruce y un rechazado."""
    mid = {m["nombre"]: m["id"] for m in c.get("/api/municipios", headers=H(t["admin"])).json()}
    def cargar(m, tipo, xmls):
        r = c.post("/api/cargas", headers=H(t["auditor"]), data={"municipio_id": mid[m], "tipo": tipo},
                   files=[("archivos", (f"{i}.xml", x)) for i, x in enumerate(xmls)])
        assert r.status_code == 201, r.text
    cargar("Acatepec", "nomina", [cfdi_xml(u(1), rfc_receptor="DASH800101AB1"), cfdi_xml(u(2, "C"), rfc_receptor="DASC800101AB1"),
                                  cfdi_xml(u(3, "D"), rfc_receptor="DASD800101AB1"), b"<roto"])
    cargar("Metlatónoc", "nomina", [cfdi_xml(u(4), rfc_receptor="DASH800101AB1")])
    for ct in c.get("/api/cargas?limit=100", headers=H(t["admin"])).json()["items"]:
        c.post(f"/api/cargas/{ct['id']}/revalidar?directo=true", headers=H(t["admin"]))
    c.post("/api/cruces/ejecutar", headers=H(t["auditor"]))
    c.post("/api/riesgo/analizar", headers=H(t["admin"]))
    c.post("/api/reportes", headers=H(t["consulta"]), json={"tipo": "mensual", "formato": "pdf"})
    return mid


def test_cada_panel_es_exclusivo_de_su_perfil(c, t):
    for rol_panel, ruta in RUTAS.items():
        assert c.get(ruta).status_code == 401
        for rol, token in t.items():
            # El administrador tiene acceso total; los demás perfiles solo a su propio panel.
            esperado = 200 if rol in (rol_panel, "admin") else 403
            assert c.get(ruta, headers=H(token)).status_code == esperado, f"{rol} → {ruta}"


def test_panel_administrador(c, t, datos):
    d = c.get(RUTAS["admin"], headers=H(t["admin"])).json()
    assert d["usuarios"]["admin"] >= 1 and d["usuarios"]["auditor"] >= 1 and d["usuarios"]["consulta"] >= 1
    assert d["municipios"]["total"] >= 85 and d["municipios"]["con_informacion"] >= 2
    assert d["municipios"]["sin_clave"] == 4                                    # los 4 municipios nuevos aún sin clave INEGI
    assert d["comprobantes"]["total"] == sum(d["comprobantes"]["por_estatus"].values()) >= 4
    assert d["comprobantes"]["por_estatus"].get("Cancelado", 0) >= 1 and d["comprobantes"]["por_estatus"].get("No Encontrado", 0) >= 1
    assert d["rechazados"]["estructura_total"] >= 1 and d["rechazados"]["estructura_7d"] >= 1
    assert d["sat_simulado"] is True
    assert d["validacion"]["sin_respuesta"] == 0 and d["validacion"]["cargas_incompletas"] == []
    # un acceso denegado debe aparecer en el panel de seguridad
    c.get("/api/usuarios", headers=H(t["auditor"]))
    seg = c.get(RUTAS["admin"], headers=H(t["admin"])).json()["seguridad"]
    assert seg["denegados_24h"] >= 1 and seg["ultimos"][0]["accion"] in ("Acceso denegado", "Inicio de sesión fallido")
    assert d["actividad"] and d["ultimo_reporte"]["tipo"] == "mensual"
    assert d["padrones"]["empleados"] >= 1


def test_panel_administrador_ve_validaciones_atoradas(c, t, datos):
    """Si hay comprobantes sin respuesta del SAT, aparecen las cargas incompletas."""
    r = c.post("/api/cargas", headers=H(t["auditor"]), data={"municipio_id": datos["Tlacoapa"], "tipo": "nomina"},
               files=[("archivos", ("a.xml", cfdi_xml(u(50), rfc_receptor="DASP800101AB1")))])
    assert r.status_code == 201                                                  # sin Redis: queda pendiente
    v = c.get(RUTAS["admin"], headers=H(t["admin"])).json()["validacion"]
    assert v["sin_respuesta"] >= 1 and v["cargas_incompletas"][0]["pendientes"] >= 1
    assert v["cargas_incompletas"][0]["municipio"] == "Tlacoapa"


def test_panel_auditor(c, t, datos):
    d = c.get(RUTAS["auditor"], headers=H(t["auditor"])).json()
    resumen = c.get("/api/alertas/resumen", headers=H(t["auditor"])).json()
    assert d["alertas"]["pendientes"] == resumen["pendientes"] and d["alertas"]["por_tipo"] == resumen["por_tipo"]
    assert 1 <= len(d["alertas"]["recientes"]) <= 8
    assert {"cfdi_cancelado", "cfdi_no_localizado", "rfc_duplicado", "xml_rechazado"} <= set(d["alertas"]["por_tipo"]) | {"xml_rechazado"}
    assert d["cruces"]["pendientes"] >= 1 and d["cruces"]["recientes"][0]["rfc"] == "DASH800101AB1"
    assert "Acatepec" in d["cruces"]["recientes"][0]["municipios"] or "Metlatónoc" in d["cruces"]["recientes"][0]["municipios"]
    riesgo = c.get("/api/riesgo/resumen", headers=H(t["auditor"])).json()
    assert d["riesgo"]["alto"] == riesgo["alto"] and d["riesgo"]["medio"] == riesgo["medio"]
    assert d["riesgo"]["sin_analizar"] >= 0
    assert d["cargas_recientes"] and all({"municipio", "pendientes_sat", "rechazados"} <= set(x) for x in d["cargas_recientes"])
    assert "mi_actividad" not in d                        # el auditor no tiene historial de actividad
    assert d["nombre"] == "Dora Dashboard"


def test_panel_del_auditor_no_expone_historial(c, t, datos):
    """El auditor ve su bandeja de trabajo, pero no un historial de su actividad."""
    admin = c.post("/api/usuarios", headers=H(t["admin"]), json={"nombre": "Otro Auditor", "email": "dash.otro@d.mx", "rol": "auditor", "password": CLAVE})
    token = c.post("/api/auth/login", json={"email": "dash.otro@d.mx", "password": CLAVE}).json()["token"]
    d = c.get(RUTAS["auditor"], headers=H(token)).json()
    assert d["nombre"] == "Otro Auditor"
    assert "mi_actividad" not in d


def test_panel_director(c, t, datos):
    d = c.get(RUTAS["consulta"], headers=H(t["consulta"])).json()
    k = d["kpis"]
    assert k["comprobantes"] == c.get("/api/resumen", headers=H(t["consulta"])).json()["total_cfdis"] >= 4
    assert 0 <= k["pct_no_vigentes"] <= 100 and abs(k["pct_vigentes"] + k["pct_no_vigentes"] - 100) < 0.2
    assert k["alertas_pendientes"] == c.get("/api/alertas/resumen", headers=H(t["consulta"])).json()["pendientes"]
    assert k["cruces_pendientes"] >= 1 and k["municipios_con_informacion"] >= 2 and k["municipios_total"] >= 85
    # por región: las 7 regiones, y los totales cuadran con los generales
    assert [r["region"] for r in d["por_region"]] == ["Acapulco", "Centro", "Costa Chica", "Costa Grande", "Montaña", "Norte", "Tierra Caliente"]
    assert sum(r["comprobantes"] for r in d["por_region"]) == k["comprobantes"]
    assert sum(r["municipios"] for r in d["por_region"]) == k["municipios_total"]
    montana = next(r for r in d["por_region"] if r["region"] == "Montaña")                 # Acatepec y Metlatónoc son de la Montaña
    assert montana["comprobantes"] >= 4 and montana["no_vigentes"] >= 2 and montana["pct_no_vigentes"] > 0
    # municipios que requieren atención: ordenados de mayor a menor riesgo alto
    altos = [m["riesgo_alto"] for m in d["municipios_atencion"]]
    assert altos == sorted(altos, reverse=True)
    assert len(d["por_mes"]) == 6 and sum(m["comprobantes"] for m in d["por_mes"]) == k["comprobantes"]
    assert d["por_mes"][-1]["comprobantes"] > 0
    assert d["alertas_por_tipo"]
    assert "reportes_recientes" not in d                  # el Director no tiene apartado de reportes generados
    # el Director genera su reporte e imprime, pero no consulta el historial (solo el administrador)
    assert c.get("/api/reportes", headers=H(t["consulta"])).status_code == 403
    assert c.get("/api/reportes", headers=H(t["admin"])).status_code == 200


def test_el_director_no_recibe_datos_de_administracion(c, t, datos):
    d = c.get(RUTAS["consulta"], headers=H(t["consulta"])).json()
    texto = str(d)
    for prohibido in ("password", "dash.aud@d.mx", "admin@prueba.mx", "ip", "seguridad", "usuarios"):
        assert prohibido not in d, prohibido
    assert "dash.aud@d.mx" not in texto and "admin@prueba.mx" not in texto
