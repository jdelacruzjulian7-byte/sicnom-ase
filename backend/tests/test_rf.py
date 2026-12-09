"""Pruebas por requerimiento funcional del modelado de negocio (RF-01 a RF-36)."""
import io

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from .helpers import cfdi_xml

CLAVE = "ClaveSegura123"
RESPUESTAS_SAT: dict = {}  # uuid -> (estado, código, detalle); si falta, el SAT responde "Vigente"


def sat_falso(rfc_emisor, rfc_receptor, total, uuid):
    from app.sat_service import SatError
    r = RESPUESTAS_SAT.get(uuid, ("Vigente", "S - Comprobante obtenido satisfactoriamente.", "EsCancelable: Cancelable sin aceptación"))
    if r == "caido":
        raise SatError("Fallo la consulta al SAT: tiempo agotado")
    return r


def u(n: int) -> str:  # UUID de prueba
    return f"B{n:07d}-0000-4000-8000-000000000000"


@pytest.fixture(scope="module")
def c():
    from app.main import app
    import app.api as api_mod
    import app.tasks as tasks_mod
    api_mod._encolar_validacion = lambda carga_id: False
    tasks_mod.consultar_estatus = sat_falso
    with TestClient(app) as cli:
        yield cli


def H(token):
    return {"Authorization": f"Bearer {token}"}


def login(c, email, password=CLAVE):
    r = c.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["token"]


@pytest.fixture(scope="module")
def t(c):
    admin = login(c, "admin@prueba.mx")
    for nombre, email, rol in (("Aurora Auditora", "aud@rf.mx", "auditor"), ("Diego Director", "con@rf.mx", "consulta")):
        r = c.post("/api/usuarios", headers=H(admin), json={"nombre": nombre, "email": email, "rol": rol, "password": CLAVE})
        assert r.status_code in (201, 409)
    # El Director solo ve los municipios que tiene asignados: para las pruebas se le asignan todos.
    director = next(u for u in c.get("/api/usuarios", headers=H(admin)).json() if u["email"] == "con@rf.mx")
    todos = [m["id"] for m in c.get("/api/municipios", headers=H(admin)).json()]
    assert c.patch(f"/api/usuarios/{director['id']}", headers=H(admin), json={"municipios_ids": todos}).status_code == 200
    return {"admin": admin, "aud": login(c, "aud@rf.mx"), "con": login(c, "con@rf.mx")}


def mid(c, t, nombre):
    return next(m["id"] for m in c.get("/api/municipios", headers=H(t["admin"])).json() if m["nombre"] == nombre)


def cargar(c, token, municipio_id, tipo, xmls):
    r = c.post("/api/cargas", headers=H(token), data={"municipio_id": municipio_id, "tipo": tipo},
               files=[("archivos", (f"{i}.xml", x)) for i, x in enumerate(xmls)])
    assert r.status_code == 201, r.text
    return r.json()


# ---------------------------------------------------------------- RF-01 a RF-03
def test_rf01_03_municipios(c, t):
    a = H(t["admin"])
    muns = c.get("/api/municipios", headers=a).json()
    assert len(muns) >= 85
    chil = next(m for m in muns if m["nombre"] == "Chilpancingo de los Bravo")
    assert chil["clave_inegi"] == "12029" and chil["region"] == "Centro" and chil["estatus"] == "activo"

    r = c.post("/api/municipios", headers=a, json={"nombre": "Municipio de Prueba", "clave_inegi": "99001", "region": "Norte"})
    assert r.status_code == 201
    nuevo = r.json()["id"]
    assert c.post("/api/municipios", headers=a, json={"nombre": "Otro", "clave_inegi": "99001"}).status_code == 409
    assert c.post("/api/municipios", headers=a, json={"nombre": "Otro", "region": "Atlantida"}).status_code == 422
    assert c.post("/api/municipios", headers=a, json={"nombre": "Otro", "clave_inegi": "12A"}).status_code == 422
    assert c.put(f"/api/municipios/{nuevo}", headers=a, json={"nombre": "Municipio de Prueba", "rfc": "MPR850101AB1",
                                                              "clave_inegi": "99001", "region": "Norte", "estatus": "inactivo"}).status_code == 200
    # consulta de municipios: los tres perfiles; alta/edición: solo administrador
    for tok in (t["aud"], t["con"]):
        assert c.get("/api/municipios", headers=H(tok)).status_code == 200
        assert c.post("/api/municipios", headers=H(tok), json={"nombre": "X"}).status_code == 403
        assert c.put(f"/api/municipios/{nuevo}", headers=H(tok), json={"nombre": "X"}).status_code == 403
    # un municipio inactivo no recibe cargas
    r = c.post("/api/cargas", headers=H(t["aud"]), data={"municipio_id": nuevo, "tipo": "nomina"},
               files=[("archivos", ("a.xml", cfdi_xml(u(900))))])
    assert r.status_code == 409
    assert all(m["estatus"] == "activo" for m in c.get("/api/municipios?solo_activos=true", headers=a).json())


# ---------------------------------------------------------------- RF-04 a RF-08
def test_rf04_08_carga_parseo_y_rechazados(c, t):
    taxco = mid(c, t, "Taxco de Alarcón")
    r = cargar(c, t["aud"], taxco, "nomina", [cfdi_xml(u(1), rfc_receptor="AAAA800101AB1"), cfdi_xml(u(1), rfc_receptor="AAAA800101AB1"),
                                              b"<hola/>", cfdi_xml(u(2), tipo="proveedor")])
    assert (r["procesados"], r["duplicados"], r["con_error"]) == (1, 1, 2)   # el proveedor no trae complemento de nómina
    r2 = cargar(c, t["aud"], taxco, "proveedor", [cfdi_xml(u(3), tipo="proveedor", rfc_emisor="PRO850101AB1", rfc_receptor="MTA850101AB1",
                                                         nombre_emisor="PROVEEDORA SA", concepto="Compra de papelería")])
    assert r2["procesados"] == 1
    # el mismo UUID en otra carga es duplicado
    assert cargar(c, t["aud"], taxco, "nomina", [cfdi_xml(u(1), rfc_receptor="AAAA800101AB1")])["duplicados"] == 1

    # RF-06: datos extraídos (concepto, periodo, receptor)
    cf = c.get("/api/cfdis?q=" + u(3), headers=H(t["aud"])).json()
    assert len(cf) == 1
    det = c.get(f"/api/cfdis/{cf[0]['id']}", headers=H(t["aud"])).json()
    assert det["concepto"] == "Compra de papelería" and det["tipo"] == "proveedor" and det["municipio"] == "Taxco de Alarcón"
    nom = c.get("/api/cfdis?q=" + u(1), headers=H(t["aud"])).json()[0]
    dn = c.get(f"/api/cfdis/{nom['id']}", headers=H(t["aud"])).json()
    assert dn["periodo"] == "2026-08" and dn["curp_receptor"] == "PELJ850101HGRRPN01"

    # RF-08: XML consultable
    x = c.get(f"/api/cfdis/{nom['id']}/xml", headers=H(t["con"]))
    assert x.status_code == 200 and u(1) in x.text
    cargas = c.get(f"/api/cargas?municipio_id={taxco}", headers=H(t["con"])).json()
    assert cargas["total"] >= 3 and all(i["municipio_id"] == taxco for i in cargas["items"])

    # RF-07: el administrador verifica los XML rechazados
    rech = c.get(f"/api/rechazados?municipio_id={taxco}&causa=estructura", headers=H(t["admin"])).json()
    assert rech["total"] == 2
    assert {i["motivo"] for i in rech["items"]} >= {"El archivo no es un CFDI (no existe el nodo Comprobante)", "El CFDI no tiene complemento de nómina"}
    ver = c.get(f"/api/rechazados/{rech['items'][0]['id']}", headers=H(t["admin"]))
    assert ver.status_code == 200 and ver.json()["contenido"]
    assert c.get(f"/api/rechazados/{rech['items'][0]['id']}", headers=H(t["aud"])).status_code == 403
    # el perfil de consulta no carga
    assert c.post("/api/cargas", headers=H(t["con"]), data={"municipio_id": taxco, "tipo": "nomina"},
                  files=[("archivos", ("a.xml", cfdi_xml(u(950))))]).status_code == 403


# ------------------------------------------------------- RF-09 a RF-12 (SAT)
def test_rf09_12_validacion_sat(c, t):
    iguala = mid(c, t, "Iguala de la Independencia")
    cargar(c, t["aud"], iguala, "nomina", [cfdi_xml(u(10), rfc_receptor="BBBB800101AB1"), cfdi_xml(u(11), rfc_receptor="CCCC800101AB1"),
                                           cfdi_xml(u(12), rfc_receptor="DDDD800101AB1")])
    cid = next(i["id"] for i in c.get("/api/cargas?municipio_id=%d" % iguala, headers=H(t["admin"])).json()["items"])
    RESPUESTAS_SAT[u(11)] = ("Cancelado", "S - Comprobante obtenido satisfactoriamente.", "EsCancelable: No cancelable")
    RESPUESTAS_SAT[u(12)] = "caido"

    # RF-12: solo el administrador reintenta; el auditor no
    assert c.post(f"/api/cargas/{cid}/revalidar?directo=true", headers=H(t["aud"])).status_code == 403
    r = c.post(f"/api/cargas/{cid}/revalidar?directo=true", headers=H(t["admin"])).json()
    assert (r["validados"], r["errores"]) == (2, 1)

    def estatus(n):
        return c.get("/api/cfdis?q=" + u(n), headers=H(t["aud"])).json()[0]
    assert estatus(10)["estatus_sat"] == "Vigente" and estatus(11)["estatus_sat"] == "Cancelado"
    assert estatus(12)["estatus_sat"] == "error_consulta"
    # RF-10: cada consulta queda en el historial, con el código de respuesta
    det = c.get(f"/api/cfdis/{estatus(11)['id']}", headers=H(t["aud"])).json()
    assert det["validaciones"][0]["estatus"] == "Cancelado" and det["validaciones"][0]["codigo_respuesta"].startswith("S -")

    # el SAT vuelve: el reintento sólo toca los pendientes o con error y agrega otra entrada al historial
    RESPUESTAS_SAT[u(12)] = ("Vigente", "S - Comprobante obtenido satisfactoriamente.", "")
    r = c.post(f"/api/cargas/{cid}/revalidar?directo=true", headers=H(t["admin"])).json()
    assert (r["validados"], r["errores"]) == (1, 0)
    assert estatus(12)["estatus_sat"] == "Vigente"
    assert len(c.get(f"/api/cfdis/{estatus(12)['id']}", headers=H(t["aud"])).json()["validaciones"]) == 2
    # la validación terminó: el comprobante cancelado generó alerta (RF-25)
    al = c.get("/api/alertas?tipo=cfdi_cancelado", headers=H(t["aud"])).json()
    assert any(u(11) in a["descripcion"] for a in al["items"])


# ------------------------------------------------------- RF-13 a RF-16 (padrones)
def test_rf13_16_padrones(c, t):
    iguala = mid(c, t, "Iguala de la Independencia")
    emp = c.get(f"/api/padron/empleados?municipio_id={iguala}", headers=H(t["con"])).json()
    rfcs = {e["rfc"] for e in emp["items"]}
    assert {"BBBB800101AB1", "DDDD800101AB1"} <= rfcs and "CCCC800101AB1" not in rfcs   # el cancelado no entra al padrón
    e = next(e for e in emp["items"] if e["rfc"] == "BBBB800101AB1")
    assert e["periodo"] == "2026-08" and float(e["monto_periodo"]) == 10000.0 and e["cfdis"] == 1
    assert e["municipio"] == "Iguala de la Independencia" and e["curp"] == "PELJ850101HGRRPN01"

    taxco = mid(c, t, "Taxco de Alarcón")
    prov = c.get(f"/api/padron/proveedores?municipio_id={taxco}", headers=H(t["aud"])).json()
    assert prov["total"] == 1
    p = prov["items"][0]
    assert p["rfc"] == "PRO850101AB1" and p["razon_social"] == "PROVEEDORA SA" and p["ultimo_concepto"] == "Compra de papelería"
    # búsqueda por nombre o RFC
    assert c.get("/api/padron/empleados?q=bbbb8001", headers=H(t["aud"])).json()["total"] == 1
    assert c.get("/api/padron/proveedores?q=proveedora", headers=H(t["aud"])).json()["total"] == 1
    # una segunda quincena del mismo empleado se acumula y el padrón conserva el último periodo
    cargar(c, t["aud"], iguala, "nomina", [cfdi_xml(u(13), rfc_receptor="BBBB800101AB1", total="2000.00", fin_pago="2026-09-15")])
    e = next(e for e in c.get(f"/api/padron/empleados?municipio_id={iguala}&q=BBBB8001", headers=H(t["aud"])).json()["items"])
    assert e["periodo"] == "2026-09" and float(e["monto_periodo"]) == 2000.0 and float(e["total_acumulado"]) == 12000.0 and e["cfdis"] == 2
    # reconstrucción manual: solo administrador
    assert c.post("/api/padron/reconstruir", headers=H(t["aud"])).status_code == 403
    assert c.post("/api/padron/reconstruir", headers=H(t["admin"])).status_code == 200


# ------------------------------------------------------- RF-17 a RF-20 (cruces)
def test_rf17_20_cruces(c, t):
    taxco, iguala, tixtla = (mid(c, t, n) for n in ("Taxco de Alarcón", "Iguala de la Independencia", "Tixtla de Guerrero"))
    # mismo RFC con nómina en dos municipios el mismo mes (RF-17)
    cargar(c, t["aud"], taxco, "nomina", [cfdi_xml(u(20), rfc_receptor="ZZZZ800101AB1", fin_pago="2026-07-31")])
    cargar(c, t["aud"], tixtla, "nomina", [cfdi_xml(u(21), rfc_receptor="ZZZZ800101AB1", fin_pago="2026-07-15")])
    # mismo RFC como empleado y como proveedor (RF-18)
    cargar(c, t["aud"], taxco, "nomina", [cfdi_xml(u(22), rfc_receptor="EEEE800101AB1", fin_pago="2026-06-30")])
    cargar(c, t["aud"], tixtla, "proveedor", [cfdi_xml(u(23), tipo="proveedor", rfc_emisor="EEEE800101AB1", rfc_receptor="MTI850101AB1", total="5000.00")])

    r = c.post("/api/cruces/ejecutar", headers=H(t["aud"])).json()
    assert r["cruces"]["municipio_duplicado"] >= 1 and r["cruces"]["empleado_proveedor"] >= 1

    # RF-19: consulta de coincidencias
    dup = c.get("/api/cruces?q=ZZZZ800101AB1", headers=H(t["con"])).json()["items"]
    assert len(dup) == 1 and dup[0]["tipo"] == "municipio_duplicado" and dup[0]["periodo"] == "2026-07"
    assert "Taxco de Alarcón" in dup[0]["municipios"] and "Tixtla de Guerrero" in dup[0]["municipios"]
    ep = c.get("/api/cruces?q=EEEE800101AB1", headers=H(t["con"])).json()["items"]
    assert len(ep) == 1 and ep[0]["tipo"] == "empleado_proveedor" and "proveedor" in ep[0]["detalle"]
    assert c.get(f"/api/cruces?municipio_id={tixtla}&tipo=municipio_duplicado", headers=H(t["con"])).json()["total"] >= 1
    assert c.get("/api/cruces/resumen", headers=H(t["con"])).json()["pendientes"] >= 2

    # RF-20: el Director resuelve la coincidencia; el auditor solo ejecuta y consulta los cruces.
    assert c.patch(f"/api/cruces/{dup[0]['id']}", headers=H(t["aud"]), json={"estatus": "revisado"}).status_code == 403
    assert c.patch(f"/api/cruces/{dup[0]['id']}", headers=H(t["con"]), json={"estatus": "revisado", "nota": "Se pidió aclaración"}).status_code == 200
    assert c.patch(f"/api/cruces/{dup[0]['id']}", headers=H(t["con"]), json={"estatus": "otro"}).status_code == 422
    # volver a ejecutar el cruce conserva lo revisado y no duplica
    c.post("/api/cruces/ejecutar", headers=H(t["aud"]))
    dup2 = c.get("/api/cruces?q=ZZZZ800101AB1", headers=H(t["con"])).json()["items"]
    assert len(dup2) == 1 and dup2[0]["estatus"] == "revisado" and dup2[0]["nota"] == "Se pidió aclaración"
    # y la alerta asociada quedó atendida
    al = [a for a in c.get("/api/alertas?tipo=rfc_duplicado", headers=H(t["aud"])).json()["items"] if "ZZZZ800101AB1" in a["descripcion"]]
    assert len(al) == 1 and al[0]["estatus"] == "atendida"


# ------------------------------------------------------- RF-21 a RF-27 (IA y alertas)
def test_rf21_27_riesgo_y_alertas(c, t):
    taxco = mid(c, t, "Taxco de Alarcón")
    # receptor genérico + emisor 69-B definitivo = riesgo alto
    cargar(c, t["aud"], taxco, "proveedor", [cfdi_xml(u(30), tipo="proveedor", rfc_emisor="FAK850101AB1", rfc_receptor="XAXX010101000", total="50000.00")])
    csv = "Listado 69-B\nNo.,RFC,Nombre del Contribuyente,Situación del contribuyente\n1,FAK850101AB1,EMPRESA FACHADA,Definitivo\n".encode()
    assert c.post("/api/riesgo/lista-69b", headers=H(t["aud"]), files={"archivo": ("l.csv", csv)}).status_code == 403
    assert c.post("/api/riesgo/lista-69b", headers=H(t["admin"]), files={"archivo": ("l.csv", csv)}).status_code == 200

    assert c.post("/api/riesgo/analizar", headers=H(t["con"])).status_code == 403
    assert c.post("/api/riesgo/analizar", headers=H(t["aud"])).status_code == 403
    r = c.post("/api/riesgo/analizar", headers=H(t["admin"])).json()                    # RF-21 (proceso del sistema)
    assert r["alto"] >= 1 and r["alertas_nuevas"] >= 1
    # RF-22 y RF-23: consulta de riesgo alto y variables que originaron la alerta
    lista = c.get("/api/riesgo/cfdis?nivel=alto&limit=200", headers=H(t["con"])).json()
    fila = next(f for f in lista if f["uuid"] == u(30))
    assert fila["nivel"] == "alto" and {"69B_DEFINITIVO", "RFC_GENERICO"} <= {m["codigo"] for m in fila["motivos"]}
    det = c.get(f"/api/cfdis/{fila['cfdi_id']}", headers=H(t["con"])).json()["riesgo"]
    assert det["score"] == fila["score"] and det["alerta_estatus"] == "pendiente"
    # RF-24: marcar la alerta de riesgo como revisada
    assert fila["alerta_id"]
    assert c.patch(f"/api/alertas/{fila['alerta_id']}", headers=H(t["aud"]), json={"estatus": "atendida"}).status_code == 403
    assert c.patch(f"/api/alertas/{fila['alerta_id']}", headers=H(t["con"]), json={"estatus": "atendida", "nota": "Revisado con el municipio"}).status_code == 200
    again = next(f for f in c.get("/api/riesgo/cfdis?nivel=alto&limit=200", headers=H(t["con"])).json() if f["uuid"] == u(30))
    assert again["alerta_estatus"] == "atendida"
    # el análisis es idempotente: no vuelve a generar la misma alerta
    assert c.post("/api/riesgo/analizar", headers=H(t["admin"])).json()["alertas_nuevas"] == 0

    # RF-25/26/27: alertas automáticas, contador de pendientes y consulta
    res = c.get("/api/alertas/resumen", headers=H(t["con"])).json()
    assert res["pendientes"] >= 1 and sum(res["por_tipo"].values()) == res["pendientes"]
    tipos = {a["tipo"] for a in c.get("/api/alertas?limit=200", headers=H(t["admin"])).json()["items"]}
    assert {"cfdi_cancelado", "rfc_duplicado", "empleado_proveedor", "xml_rechazado", "riesgo_ia"} <= tipos
    pend = c.get("/api/alertas?estatus=pendiente&limit=200", headers=H(t["admin"])).json()
    assert pend["total"] == res["pendientes"] and all(a["estatus"] == "pendiente" for a in pend["items"])
    assert c.get(f"/api/alertas?municipio_id={taxco}", headers=H(t["aud"])).json()["total"] >= 1
    assert c.patch("/api/alertas/999999", headers=H(t["aud"]), json={"estatus": "atendida"}).status_code == 403
    assert c.patch("/api/alertas/999999", headers=H(t["con"]), json={"estatus": "atendida"}).status_code == 404
    assert c.patch(f"/api/alertas/{fila['alerta_id']}", headers=H(t["con"]), json={"estatus": "pendiente"}).status_code == 200


# ------------------------------------------------------- RF-28 a RF-31 (reportes)
def test_rf28_31_reportes(c, t):
    taxco = mid(c, t, "Taxco de Alarcón")
    a = H(t["admin"])
    # el auditor no tiene acceso al módulo de reportes
    assert c.post("/api/reportes", headers=H(t["aud"]), json={"tipo": "semanal", "formato": "pdf"}).status_code == 403
    assert c.get("/api/reportes", headers=H(t["aud"])).status_code == 403
    for carga in c.get(f"/api/cargas?municipio_id={taxco}", headers=H(t["admin"])).json()["items"]:
        c.post(f"/api/cargas/{carga['id']}/revalidar?directo=true", headers=H(t["admin"]))   # el reporte cuenta validaciones
    # los tres tipos y los dos formatos; el Director (consulta) también puede generarlos
    r = c.post("/api/reportes", headers=a, json={"tipo": "municipio", "formato": "pdf", "municipio_id": taxco})
    assert r.status_code == 201
    pdf = r.json()
    assert pdf["municipios"] == "Taxco de Alarcón" and pdf["total_alertas"] >= 1 and pdf["total_validaciones"] >= 1 and pdf["tamano"] > 2000
    # el Director solo descarga lo que él genera; el historial es del administrador
    assert c.get(f"/api/reportes/{pdf['id']}/descargar", headers=H(t["con"])).status_code == 403
    d = c.get(f"/api/reportes/{pdf['id']}/descargar", headers=a)
    assert d.status_code == 200 and d.content.startswith(b"%PDF") and "taxco_de_alarcon" in d.headers["content-disposition"]

    x = c.post("/api/reportes", headers=H(t["con"]), json={"tipo": "mensual", "formato": "xlsx"})
    assert x.status_code == 201
    assert c.get(f"/api/reportes/{x.json()['id']}/descargar", headers=H(t["con"])).status_code == 200
    wb = load_workbook(io.BytesIO(c.get(f"/api/reportes/{x.json()['id']}/descargar", headers=a).content))
    assert wb.sheetnames == ["Resumen", "Por municipio", "Comprobantes", "Hallazgos", "Alertas", "Cruces de RFC"]
    assert len(list(wb["Por municipio"].iter_rows(min_row=2, values_only=True))) >= 85
    sem = c.post("/api/reportes", headers=a, json={"tipo": "semanal", "formato": "pdf"})
    assert sem.status_code == 201

    xm = c.post("/api/reportes", headers=a, json={"tipo": "municipio", "formato": "xlsx", "municipio_id": taxco}).json()
    wb = load_workbook(io.BytesIO(c.get(f"/api/reportes/{xm['id']}/descargar", headers=a).content))
    assert "Por municipio" not in wb.sheetnames
    filas = list(wb["Comprobantes"].iter_rows(min_row=2, values_only=True))
    assert filas and all(f[1] == "Taxco de Alarcón" for f in filas)
    assert any(f[10] == "Compra de papelería" for f in filas)                       # el concepto viaja al reporte

    # RF-29: filtros por municipio y periodo (un periodo sin actividad no trae comprobantes)
    vacio = c.post("/api/reportes", headers=a, json={"tipo": "municipio", "formato": "xlsx", "municipio_id": taxco,
                                                     "desde": "2020-01-01", "hasta": "2020-01-31"}).json()
    wb = load_workbook(io.BytesIO(c.get(f"/api/reportes/{vacio['id']}/descargar", headers=a).content))
    assert list(wb["Comprobantes"].iter_rows(min_row=2, values_only=True)) == []
    assert vacio["periodo_inicio"] == "2020-01-01"

    # RF-31: historial con filtros (solo administrador)
    assert c.get("/api/reportes", headers=H(t["con"])).status_code == 403
    hist = c.get("/api/reportes", headers=a).json()
    assert hist["total"] >= 5 and hist["items"][0]["id"] > hist["items"][-1]["id"]
    assert all(i["municipio_id"] == taxco for i in c.get(f"/api/reportes?municipio_id={taxco}", headers=a).json()["items"])
    assert all(i["tipo"] == "semanal" for i in c.get("/api/reportes?tipo=semanal", headers=a).json()["items"])
    # validaciones
    assert c.post("/api/reportes", headers=a, json={"tipo": "municipio", "formato": "pdf"}).status_code == 422
    assert c.post("/api/reportes", headers=a, json={"tipo": "anual", "formato": "pdf"}).status_code == 422
    assert c.post("/api/reportes", headers=a, json={"tipo": "mensual", "formato": "doc"}).status_code == 422
    assert c.post("/api/reportes", headers=a, json={"tipo": "mensual", "formato": "pdf", "desde": "2026-09-30", "hasta": "2026-09-01"}).status_code == 422
    assert c.get("/api/reportes/999999/descargar", headers=a).status_code == 404
    assert c.get(f"/api/reportes/{pdf['id']}/descargar").status_code == 401
    # si el archivo ya no existe en disco, se avisa en lugar de fallar
    import os
    from app.config import settings
    from app.database import SessionLocal
    from app.models import ReporteGenerado
    with SessionLocal() as db:
        os.remove(os.path.join(settings.reportes_dir, db.get(ReporteGenerado, sem.json()["id"]).archivo))
    assert c.get(f"/api/reportes/{sem.json()['id']}/descargar", headers=a).status_code == 410


# ------------------------------------------------------- RF-32 a RF-36 (usuarios y bitácora)
def test_rf32_36_perfiles_y_bitacora(c, t):
    adm = H(t["admin"])
    # RF-32: los tres perfiles existen; uno inválido se rechaza
    usuarios = {u_["email"]: u_["rol"] for u_ in c.get("/api/usuarios", headers=adm).json()}
    assert usuarios["aud@rf.mx"] == "auditor" and usuarios["con@rf.mx"] == "consulta"
    assert c.post("/api/usuarios", headers=adm, json={"nombre": "X", "email": "x@rf.mx", "rol": "director", "password": CLAVE}).status_code == 422
    # RF-33: matriz de permisos
    for ruta in ("/api/usuarios", "/api/bitacora/resumen"):
        assert c.get(ruta, headers=H(t["aud"])).status_code == 403
    assert c.get("/api/usuarios", headers=H(t["con"])).status_code == 403
    assert c.get("/api/bitacora", headers=H(t["aud"])).status_code == 403          # el auditor no ve la bitácora

    # RF-34: las operaciones quedaron registradas, con módulo, usuario e IP
    b = c.get("/api/bitacora?limit=200", headers=adm).json()
    acciones = {(i["modulo"], i["accion"]) for i in b["items"]}
    assert ("carga y validación", "Carga de XML") in acciones and ("cruces", "Ejecución de cruces de RFC") in acciones
    assert ("alertas", "Alerta atendida") in acciones and ("reportes", "Generación de reporte") in acciones
    assert ("seguridad", "Inicio de sesión") in acciones and ("riesgo IA", "Análisis de riesgo (IA)") in acciones
    carga = next(i for i in b["items"] if i["accion"] == "Carga de XML")
    assert carga["usuario"] and carga["ip"] and carga["resultado"] == "ok"

    # PROC-08 paso 5: los accesos no autorizados se registran y avisan al administrador
    den = c.get("/api/bitacora?resultado=denegado&limit=200", headers=adm).json()
    assert den["total"] >= 3 and any(i["accion"] == "Acceso denegado" for i in den["items"])
    assert c.get("/api/bitacora/resumen", headers=adm).json()["denegados_24h"] >= 3
    c.post("/api/auth/login", json={"email": "aud@rf.mx", "password": "incorrecta"})
    assert any(i["accion"] == "Inicio de sesión fallido" and i["email"] == "aud@rf.mx"
               for i in c.get("/api/bitacora?resultado=denegado&limit=10", headers=adm).json()["items"])
    c.post("/api/auth/logout", headers=H(t["aud"]))

    # RF-35: por usuario (solo administrador)
    aud_id = next(u_["id"] for u_ in c.get("/api/usuarios", headers=adm).json() if u_["email"] == "aud@rf.mx")
    por_usuario = c.get(f"/api/bitacora?usuario_id={aud_id}&limit=200", headers=adm).json()
    assert por_usuario["total"] >= 3 and all(i["email"] == "aud@rf.mx" for i in por_usuario["items"])
    assert c.get(f"/api/bitacora?usuario_id={aud_id}", headers=H(t["con"])).status_code == 403
    # RF-36: por módulo y fecha (solo administrador: el Director no consulta la bitácora)
    assert c.get("/api/bitacora", headers=H(t["con"])).status_code == 403
    r = c.get("/api/bitacora?modulo=cruces&desde=2020-01-01&hasta=2099-12-31", headers=adm).json()
    assert r["total"] >= 1 and all(i["modulo"] == "cruces" for i in r["items"])
    assert c.get("/api/bitacora?desde=2099-01-01", headers=adm).json()["total"] == 0
    assert "cruces" in c.get("/api/bitacora/modulos", headers=adm).json()
