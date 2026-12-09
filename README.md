# SICNOM-ASE

Sistema de validación y cruce de nóminas municipales y detección asistida por IA de CFDI potencialmente apócrifos
(Residencia Profesional, ITCh · Auditoría Superior del Estado de Guerrero).

Backend **FastAPI** + **PostgreSQL** + **Celery/Redis** · Frontend **React** · Análisis con **pandas** y **scikit-learn** · **Docker**.
Cumple los 36 requerimientos funcionales del modelado de negocio: ver [`docs/Trazabilidad_RF.md`](docs/Trazabilidad_RF.md).

## Cómo arrancarlo (primera vez)

1. Instala **Docker Desktop** (incluye Docker Compose) y **Git**.
2. Abre una terminal en esta carpeta.
3. Revisa el archivo `.env` (ya viene uno de ejemplo). Para uso real cambia al menos `SECRET_KEY` y `ADMIN_PASSWORD`
   (instrucciones dentro del archivo).
4. Ejecuta:
   ```bash
   docker compose up --build
   ```
5. Abre **http://localhost:5173** e inicia sesión con el administrador de `.env`
   (por defecto `admin@sicnom.local` / `Cambia-esta-clave-123`). **Cámbiala en "Mi cuenta".**

Al arrancar, el sistema crea solo la base de datos (migraciones con Alembic), carga el catálogo de los 85 municipios y crea al
administrador. La documentación interactiva de la API está en http://localhost:8000/docs.

Para detenerlo: `Ctrl + C`. Los datos se conservan en el volumen de Docker (`docker compose down -v` los borra).

## Novedades de esta versión

- **Tres paneles de inicio, uno por perfil:** administrador (estado del sistema, validaciones atoradas, seguridad), auditor (bandeja de trabajo con
  alertas y coincidencias por atender) y consulta/Director (panel ejecutivo con comparativo por región). Cada panel es exclusivo de su perfil: el servidor
  rechaza que otro perfil pida sus datos.
- **Carga de carpetas completas:** botón «Seleccionar carpeta» o arrastrar la carpeta (con subcarpetas). Ignora lo que no es XML, aparta los XML inválidos
  y envía las carpetas grandes por lotes de 200 como una sola carga, con barra de avance y opción de cancelar. Probado con 1,000 archivos en ~2 s.
- **Modo demostración del SAT** (`SAT_SIMULADO=true` en `.env`) para probar con comprobantes ficticios; en producción el sistema se niega a arrancar con él activo.
- **Paquete de ejemplo** (`ejemplos/`): generador de CFDI ficticios con casos de cruces, riesgo y rechazos, y de una carpeta grande.

## Primeros pasos en el sistema

1. **Usuarios** (administrador): crea a los auditores y al Director de Auditoría (perfil *Consulta*).
2. **Municipios**: captura el **RFC** de cada municipio (permite detectar nóminas emitidas por alguien distinto al municipio) y las
   **claves INEGI** de los 4 municipios nuevos (Las Vigas, San Nicolás, Santa Cruz del Rincón y Ñuu Savi).
3. **Análisis de riesgo** (administrador): sube el CSV de la lista **69-B** del SAT.
4. **Cargar comprobantes** (auditor): elige municipio y tipo (nómina o proveedores) y sube los XML. Los inválidos quedan en
   *Cargas y XML rechazados*.
5. Los comprobantes se validan ante el SAT en segundo plano; luego revisa **Alertas**, **Cruces de RFC** y **Análisis de riesgo**.
6. **Reportes**: semanal, mensual o por municipio, en PDF o Excel. El Director los genera e imprime en el momento; solo el administrador consulta el historial.

## Perfiles

| Acción | Administrador | Auditor | Consulta (Director) |
|---|---|---|---|
| Consultar municipios, comprobantes, padrones, cruces, alertas y riesgo | sí | sí | sí |
| Cargar XML y ejecutar cruces | sí | sí | no |
| Atender alertas y coincidencias | sí | no | sí |
| Generar y descargar reportes propios | sí | no | sí |
| Ver el historial de reportes generados | sí | no | no |
| Ver el contenido de un XML rechazado, reintentar la validación ante el SAT | sí | no | no |
| Editar municipios, cargar la lista 69-B, administrar usuarios | sí | no | no |
| Bitácora por módulo y fecha | sí | no | no |
| Bitácora por usuario y aviso de accesos denegados | sí | no | no |

## Pruebas

**Backend** (no necesita Docker, usa SQLite):
```bash
cd backend && pip install -r requirements.txt && python -m pytest -q tests
```
Contra PostgreSQL real (base vacía o desechable): `TEST_DATABASE_URL=postgresql+psycopg2://... python -m pytest -q tests`.

**Interfaz de extremo a extremo** (la interfaz real contra el backend real con un SAT simulado):
```bash
pip install -r backend/requirements.txt
python pruebas_e2e/servidor.py &        # backend de pruebas en :8000 con base temporal
python pruebas_e2e/sembrar.py           # datos de ejemplo
cd frontend && npm install && npm test
```

**Rendimiento** (actividad 21): con una base PostgreSQL desechable,
```bash
cd backend
PERF_DATABASE_URL=postgresql+psycopg2://usuario:clave@localhost:5432/prueba python -m scripts.prueba_rendimiento \
    --municipios 85 --por-municipio 200 --proveedores 30
```
Imprime tiempos de carga, validación, padrones, cruces, análisis, consultas y reportes.

## Producción

Usa `docker-compose.prod.yml` (gunicorn, nginx, sin puertos de base de datos expuestos). Requiere `ENTORNO=produccion`,
`SECRET_KEY` propia de 32 o más caracteres, `HTTPS=true` y contraseñas propias: **si falta alguno, el sistema se niega a arrancar**.
Ese archivo y la configuración de nginx **no se pudieron probar** donde se desarrolló: pruébalos en un servidor de pruebas.

## Limitaciones conocidas

Ver la sección final de [`docs/Trazabilidad_RF.md`](docs/Trazabilidad_RF.md): servicio real del SAT, Celery con Redis real y la
configuración de producción sin probar (el entorno de desarrollo con Docker sí se verificó); notificaciones solo dentro del
sistema; reportes generados a petición, no programados.
