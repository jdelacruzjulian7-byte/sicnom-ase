"""Siembra datos de ejemplo en el servidor de pruebas (usuarios, cargas, validaciones, cruces, riesgo y un reporte)."""
import sys, httpx
import os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend"))
from tests.helpers import cfdi_xml
B = "http://127.0.0.1:8000"
c = httpx.Client(base_url=B, timeout=60)
tok = c.post("/api/auth/login", json={"email": "admin@e2e.mx", "password": "ClaveSegura123"}).json()["token"]
H = {"Authorization": f"Bearer {tok}"}
for nombre, email, rol in (("Aurora Auditora", "aud@e2e.mx", "auditor"), ("Diego Director", "dir@e2e.mx", "consulta")):
    c.post("/api/usuarios", headers=H, json={"nombre": nombre, "email": email, "rol": rol, "password": "ClaveSegura123"})
mid = {m["nombre"]: m["id"] for m in c.get("/api/municipios", headers=H).json()}
# El Director solo ve los municipios que tiene asignados: en las pruebas se le asignan todos.
director = next(u for u in c.get("/api/usuarios", headers=H).json() if u["email"] == "dir@e2e.mx")
c.patch(f"/api/usuarios/{director['id']}", headers=H, json={"municipios_ids": list(mid.values())})
# En el modo demostración del SAT: UUID que empieza con C = cancelado, D = no localizado, otra letra = vigente
u = lambda n: f"{'C' if n == 2 else 'D' if n == 3 else 'E'}{n:07d}-0000-4000-8000-000000000000"
def carga(m, tipo, xmls):
    r = c.post("/api/cargas", headers=H, data={"municipio_id": mid[m], "tipo": tipo}, files=[("archivos", (f"{i}.xml", x)) for i, x in enumerate(xmls)])
    assert r.status_code == 201, r.text
    return r.json()
carga("Taxco de Alarcón", "nomina", [cfdi_xml(u(1), rfc_receptor="AAAA800101AB1"), cfdi_xml(u(2), rfc_receptor="BBBB800101AB1"),
                                    cfdi_xml(u(3), rfc_receptor="CCCC800101AB1"), cfdi_xml(u(4), rfc_receptor="ZZZZ800101AB1", fin_pago="2026-07-31"), b"<hola/>"])
carga("Tixtla de Guerrero", "nomina", [cfdi_xml(u(5), rfc_receptor="ZZZZ800101AB1", fin_pago="2026-07-15"),
                                       cfdi_xml(u(6), rfc_receptor="EEEE800101AB1", fin_pago="2026-06-30")])
carga("Tixtla de Guerrero", "proveedor", [cfdi_xml(u(7), tipo="proveedor", rfc_emisor="EEEE800101AB1", rfc_receptor="MTI850101AB1", total="5000.00", concepto="Servicios de consultoría"),
                                          cfdi_xml(u(8), tipo="proveedor", rfc_emisor="FAK850101AB1", rfc_receptor="XAXX010101000", total="50000.00")])
csv = "Listado\nNo.,RFC,Nombre del Contribuyente,Situación del contribuyente\n1,FAK850101AB1,EMPRESA FACHADA,Definitivo\n".encode()
c.post("/api/riesgo/lista-69b", headers=H, files={"archivo": ("l.csv", csv)})
for cg in c.get("/api/cargas", headers=H).json()["items"]:
    c.post(f"/api/cargas/{cg['id']}/revalidar?directo=true", headers=H)
c.post("/api/riesgo/analizar", headers=H)
c.post("/api/cruces/ejecutar", headers=H)
c.post("/api/reportes", headers=H, json={"tipo": "mensual", "formato": "pdf"})
print("sembrado:", c.get("/api/resumen", headers=H).json(), c.get("/api/alertas/resumen", headers=H).json())
