"""Prueba de rendimiento con volumen representativo (actividad 21 del cronograma).

Genera municipios con miles de CFDI de nómina y de proveedores (con coincidencias de RFC a propósito), los carga por la API
real y mide cada etapa: carga, validación (SAT simulado), padrones, cruces, análisis de riesgo, alertas, consultas y reportes.

Uso (con una base PostgreSQL VACÍA o desechable; NO la apuntes a datos reales):
    PERF_DATABASE_URL=postgresql+psycopg2://usuario:clave@localhost:5432/prueba_rendimiento \
        python -m scripts.prueba_rendimiento --municipios 85 --por-municipio 200 --proveedores 30
"""
import argparse
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def configurar_entorno():
    url = os.environ.get("PERF_DATABASE_URL")
    if not url:
        sys.exit("Define PERF_DATABASE_URL con una base PostgreSQL desechable.")
    os.environ.update(DATABASE_URL=url, ADMIN_EMAIL="admin@rendimiento.mx", ADMIN_PASSWORD="ClaveSegura123",
                      SECRET_KEY="clave-de-rendimiento-" + "x" * 24, REPORTES_DIR=tempfile.mkdtemp(),
                      REDIS_URL="redis://127.0.0.1:1/0", LOGIN_MAX_POR_IP="1000000")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--municipios", type=int, default=85)
    ap.add_argument("--por-municipio", type=int, default=200, help="CFDI de nómina por municipio")
    ap.add_argument("--proveedores", type=int, default=30, help="CFDI de proveedores por municipio")
    ap.add_argument("--lote", type=int, default=500, help="archivos por carga")
    a = ap.parse_args()
    configurar_entorno()

    from fastapi.testclient import TestClient
    import app.api as api_mod
    import app.tasks as tasks_mod
    from app.main import app
    from tests.helpers import cfdi_xml

    api_mod._encolar_validacion = lambda carga_id: False
    tasks_mod.consultar_estatus = lambda *_: ("Vigente", "S - Comprobante obtenido satisfactoriamente.", "")

    tiempos = {}

    def medir(nombre):
        class _M:
            def __enter__(s): s.t = time.perf_counter()
            def __exit__(s, *e): tiempos[nombre] = time.perf_counter() - s.t
        return _M()

    with TestClient(app) as c:
        tok = c.post("/api/auth/login", json={"email": "admin@rendimiento.mx", "password": "ClaveSegura123"}).json()["token"]
        H = {"Authorization": f"Bearer {tok}"}
        munis = c.get("/api/municipios", headers=H).json()[: a.municipios]
        compartidos = max(1, a.por_municipio // 20)          # ~5% de los empleados cobra en otros municipios
        contador, total_nomina, total_prov = 0, 0, 0

        def xmls_nomina(m_idx):
            nonlocal contador
            for e in range(a.por_municipio):
                contador += 1
                propio = e >= compartidos
                # los "compartidos" usan el mismo RFC en todos los municipios (y el mismo mes): deben salir como cruce
                rfc = (f"{chr(65 + m_idx % 26)}{chr(65 + (m_idx // 26) % 26)}{chr(65 + e % 26)}X{e + m_idx * 1000:06d}AB1" if propio
                       else f"SHA{chr(65 + e % 26)}{e + 900000:06d}AB1")
                yield cfdi_xml(f"{contador:08X}-0000-4000-8000-{m_idx:012d}", rfc_receptor=rfc, total=f"{9000 + (e * 37) % 4000}.50",
                               fin_pago=f"2026-0{1 + (e % 8 if propio else 3)}-15", nombre_receptor=f"EMPLEADO {m_idx}-{e}")

        def xmls_prov(m_idx):
            nonlocal contador
            for p in range(a.proveedores):
                contador += 1
                rfc = f"PRO{m_idx % 10}{p:06d}AB1" if p % 10 else f"{chr(65 + m_idx % 26)}{chr(65 + (m_idx // 26) % 26)}{chr(65 + p % 26)}X{p + 900000:06d}AB1"
                yield cfdi_xml(f"{contador:08X}-0000-4000-8000-{m_idx:012d}", tipo="proveedor", rfc_emisor=rfc, total=f"{1000 + (p * 911) % 90000}.00",
                               concepto=f"Servicio {p}", nombre_emisor=f"PROVEEDOR {p}", fecha=f"2026-0{1 + p % 8}-10T09:00:00")

        def cargar(m, tipo, gen):
            nonlocal total_nomina, total_prov
            lote = []
            for x in gen:
                lote.append(x)
                if len(lote) == a.lote:
                    enviar(m, tipo, lote); lote = []
            if lote:
                enviar(m, tipo, lote)

        def enviar(m, tipo, lote):
            nonlocal total_nomina, total_prov
            r = c.post("/api/cargas", headers=H, data={"municipio_id": m["id"], "tipo": tipo}, files=[("archivos", (f"{i}.xml", x)) for i, x in enumerate(lote)])
            assert r.status_code == 201, r.text
            j = r.json()
            assert j["con_error"] == 0 and j["duplicados"] == 0, j
            if tipo == "nomina": total_nomina += j["procesados"]
            else: total_prov += j["procesados"]

        print(f"Generando y cargando {a.municipios} municipios x ({a.por_municipio} nómina + {a.proveedores} proveedores)...", flush=True)
        with medir("1. Carga de XML (lectura, validación de estructura, guardado y padrón)"):
            for i, m in enumerate(munis):
                cargar(m, "nomina", xmls_nomina(i))
                cargar(m, "proveedor", xmls_prov(i))
        total = total_nomina + total_prov

        with medir("2. Validación ante el SAT (simulado) de todas las cargas"):
            pagina = 0
            while True:
                items = c.get(f"/api/cargas?skip={pagina * 100}&limit=100", headers=H).json()["items"]
                if not items: break
                for ct in items:
                    r = c.post(f"/api/cargas/{ct['id']}/revalidar?directo=true", headers=H)
                    assert r.status_code == 200, r.text
                pagina += 1
        with medir("3. Reconstrucción de padrones (todo el estado)"):
            assert c.post("/api/padron/reconstruir", headers=H).status_code == 200
        with medir("4. Cruce de RFC entre municipios y empleado-proveedor"):
            cr = c.post("/api/cruces/ejecutar", headers=H).json()["cruces"]
        with medir("5. Análisis de riesgo (reglas + modelo estadístico)"):
            ri = c.post("/api/riesgo/analizar", headers=H).json()

        def consulta(ruta, n=5):
            ms = []
            for _ in range(n):
                t = time.perf_counter()
                r = c.get(ruta, headers=H)
                assert r.status_code == 200, (ruta, r.text[:200])
                ms.append((time.perf_counter() - t) * 1000)
            return statistics.median(ms)

        mid = munis[0]["id"]
        rfc_buscado = c.get(f"/api/padron/empleados?municipio_id={mid}&limit=1", headers=H).json()["items"][0]["rfc"]
        consultas = {
            "GET /api/resumen": "/api/resumen",
            "GET /api/cfdis (un municipio)": f"/api/cfdis?municipio_id={mid}&limit=50",
            "GET /api/cfdis?q=RFC (búsqueda por RFC)": f"/api/cfdis?q={rfc_buscado}",
            "GET /api/padron/empleados (un municipio)": f"/api/padron/empleados?municipio_id={mid}",
            "GET /api/padron/empleados?q= (búsqueda)": "/api/padron/empleados?q=EMPLEADO 3-1",
            "GET /api/cruces": "/api/cruces?estatus=pendiente",
            "GET /api/alertas": "/api/alertas?estatus=pendiente",
            "GET /api/riesgo/cfdis (riesgo alto)": "/api/riesgo/cfdis?nivel=alto",
            "GET /api/bitacora": "/api/bitacora",
        }
        latencias = {k: consulta(v) for k, v in consultas.items()}

        reportes = {}
        for nombre, cuerpo in (("Reporte PDF de un municipio", {"tipo": "municipio", "formato": "pdf", "municipio_id": mid, "desde": "2025-01-01", "hasta": "2026-12-31"}),
                               ("Reporte Excel de un municipio", {"tipo": "municipio", "formato": "xlsx", "municipio_id": mid, "desde": "2025-01-01", "hasta": "2026-12-31"}),
                               ("Reporte PDF de todo el estado", {"tipo": "mensual", "formato": "pdf", "desde": "2025-01-01", "hasta": "2026-12-31"}),
                               ("Reporte Excel de todo el estado", {"tipo": "mensual", "formato": "xlsx", "desde": "2025-01-01", "hasta": "2026-12-31"})):
            t = time.perf_counter()
            r = c.post("/api/reportes", headers=H, json=cuerpo)
            assert r.status_code == 201, r.text
            reportes[nombre] = (time.perf_counter() - t, r.json()["tamano"])

        res = c.get("/api/resumen", headers=H).json()

    print("\n" + "=" * 78)
    print(f"VOLUMEN: {a.municipios} municipios, {total:,} CFDI ({total_nomina:,} nómina, {total_prov:,} proveedores)")
    print(f"En base: {res['empleados']:,} empleados y {res['proveedores']:,} proveedores en padrón; "
          f"{cr['municipio_duplicado']:,} cruces entre municipios, {cr['empleado_proveedor']:,} empleado-proveedor; "
          f"riesgo: {ri['alto']:,} alto, {ri['medio']:,} medio, {ri['bajo']:,} bajo")
    print("=" * 78)
    for nombre, seg in tiempos.items():
        extra = f"  ({total / seg:,.0f} CFDI/s)" if nombre.startswith(("1.", "2.")) else ""
        print(f"{nombre:<78} {seg:8.1f} s{extra}")
    print("-" * 78 + "\nConsultas (mediana de 5 llamadas):")
    for nombre, ms in latencias.items():
        print(f"  {nombre:<60} {ms:8.0f} ms")
    print("Reportes:")
    for nombre, (seg, tam) in reportes.items():
        print(f"  {nombre:<60} {seg:8.1f} s   {tam / 1000:,.0f} KB")


if __name__ == "__main__":
    main()
