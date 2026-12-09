# Trazabilidad: requerimientos del modelado de negocio → sistema

Documento de referencia: *SICNOM-ASE – Modelado de Negocio* (RF-01 a RF-36, CU-01 a CU-10, ART-01 a ART-10).
La columna **Prueba** indica la prueba automatizada que lo verifica (backend: `backend/tests/`, interfaz: `frontend/src/test/e2e.test.jsx`).

| RF | Requerimiento | Dónde se usa (pantalla) | Endpoint / módulo | Prueba |
|---|---|---|---|---|
| RF-01 | Registro de municipio | Municipios (admin) | `POST /api/municipios` | test_rf01_03 |
| RF-02 | Consulta de municipios | Municipios | `GET /api/municipios` | test_rf01_03, e2e |
| RF-03 | Actualización de datos del municipio | Municipios → Editar | `PUT /api/municipios/{id}` | test_rf01_03 |
| RF-04 | Carga de XML de nómina | Cargar comprobantes | `POST /api/cargas` (tipo nómina) | test_rf04_08, e2e |
| RF-05 | Carga de XML de proveedores | Cargar comprobantes | `POST /api/cargas` (tipo proveedor) | test_rf04_08 |
| RF-06 | Parseo automático de XML | (automático) | `cfdi_parser.py` | test_parser, test_rf04_08 |
| RF-07 | Verificación de estructura del XML | Cargas y XML rechazados | `GET /api/rechazados`, `/rechazados/{id}` (contenido: admin) | test_rf04_08, e2e |
| RF-08 | Consulta de XML cargados por municipio | Cargas · Comprobantes · detalle | `GET /api/cargas`, `/cfdis`, `/cfdis/{id}/xml` | test_rf04_08 |
| RF-09 | Envío de CFDI a validación del SAT | (segundo plano) | `tasks.py` + `sat_service.py` | test_sat, test_rf09_12 |
| RF-10 | Registro de resultado de validación | Detalle del comprobante | tabla `validaciones_sat` (historial) | test_rf09_12 |
| RF-11 | Consulta de estatus de CFDI | Comprobantes · detalle | `GET /api/cfdis`, `/cfdis/{id}` | test_rf09_12, e2e |
| RF-12 | Reintento ante error de conexión | Cargas · Cargar | reintento automático (Celery) y `POST /api/cargas/{id}/revalidar` (admin) | test_rf09_12 |
| RF-13 | Registro automático de empleado | (automático) | `padrones.py` | test_rf13_16 |
| RF-14 | Registro automático de proveedor | (automático) | `padrones.py` | test_rf13_16 |
| RF-15 | Consulta de padrón de empleados | Empleados y proveedores | `GET /api/padron/empleados` | test_rf13_16, e2e |
| RF-16 | Consulta de padrón de proveedores | Empleados y proveedores | `GET /api/padron/proveedores` | test_rf13_16, e2e |
| RF-17 | Cruce de RFC entre municipios | Cruces de RFC | `cruces.py` · `POST /api/cruces/ejecutar` | test_rf17_20, e2e |
| RF-18 | Cruce de RFC empleado–proveedor | Cruces de RFC | `cruces.py` | test_rf17_20 |
| RF-19 | Consulta de coincidencias | Cruces de RFC | `GET /api/cruces` | test_rf17_20, e2e |
| RF-20 | Marcado de coincidencia como revisada | Cruces de RFC | `PATCH /api/cruces/{id}` (con nota) | test_rf17_20 |
| RF-21 | Indicador de riesgo por CFDI (IA) | Análisis de riesgo | `riesgo.py` · `POST /api/riesgo/analizar` | test_riesgo, test_rf21_27 |
| RF-22 | Consulta de CFDI con riesgo alto | Análisis de riesgo | `GET /api/riesgo/cfdis?nivel=alto` | test_rf21_27 |
| RF-23 | Variables que originaron la alerta | Análisis de riesgo · detalle | motivos con puntos por regla | test_rf21_27 |
| RF-24 | Marcado de alerta de riesgo como revisada | Análisis de riesgo · detalle · Alertas | `PATCH /api/alertas/{id}` | test_rf21_27 |
| RF-25 | Generación automática de alerta | (automático) | `alertas.py` (idempotente) | test_rf21_27 |
| RF-26 | Notificación al personal auditor | Menú lateral y Resumen | contador de pendientes (`GET /api/alertas/resumen`) | e2e |
| RF-27 | Consulta de alertas pendientes | Alertas | `GET /api/alertas` | test_rf21_27, e2e |
| RF-28 | Generación de reporte administrativo | Reportes | `POST /api/reportes` (semanal, mensual, por municipio) | test_rf28_31, e2e |
| RF-29 | Filtrado por municipio y periodo | Reportes | parámetros `municipio_id`, `desde`, `hasta` | test_rf28_31 |
| RF-30 | Exportación de reportes | Reportes | PDF y Excel | test_rf28_31 |
| RF-31 | Consulta de reportes generados | Reportes → historial (solo admin) | `GET /api/reportes`, `/reportes/{id}/descargar` | test_rf28_31, e2e |
| RF-32 | Registro de usuario y perfil | Usuarios (admin) | `POST/PATCH /api/usuarios` | test_rf32_36 |
| RF-33 | Control de acceso según perfil | todo el sistema | `deps.py` (`requiere_rol`) · menú por perfil | test_rf32_36, e2e |
| RF-34 | Registro de bitácora | (automático) | `bitacora.py` | test_rf32_36 |
| RF-35 | Bitácora por usuario | Bitácora (admin) | `GET /api/bitacora?usuario_id=` | test_rf32_36 |
| RF-36 | Bitácora por módulo y fecha | Bitácora (solo admin) | `GET /api/bitacora?modulo=&desde=&hasta=` | test_rf32_36, e2e |

## Artefactos (ART) → tablas

| Artefacto | Tabla | Notas |
|---|---|---|
| ART-01 Municipio | `municipios` | clave INEGI, región, estatus, RFC |
| ART-02 / ART-03 CFDI de nómina / proveedores | `cfdis` | un solo registro por UUID; el tipo distingue nómina de proveedores |
| ART-04 Resultado de validación | `validaciones_sat` | una fila por consulta (historial); el último estatus también queda en `cfdis` |
| ART-05 Empleado | `empleados` | por municipio y RFC |
| ART-06 Proveedor | `proveedores` | por municipio y RFC |
| ART-07 Coincidencia de RFC | `cruces` | con estatus pendiente/revisado y nota |
| ART-08 Alerta | `alertas` | tipos: CFDI cancelado, no localizado, RFC duplicado, empleado-proveedor, XML rechazado, riesgo IA |
| ART-09 Reporte administrativo | `reportes_generados` | el archivo se guarda en disco (`REPORTES_DIR`) |
| ART-10 Bitácora | `bitacora` | |
| (apoyo) | `xml_rechazados`, `analisis_riesgo`, `lista_69b`, `usuarios`, `cargas`, `intentos_login` | |

## Decisiones y supuestos (confírmalos con tu asesor)

1. **Quién carga los XML.** El modelado nombra al Municipio (ACT-04) como actor de RF-04 y RF-05, pero el anteproyecto dice que el sistema es solo para personal de la ASE. Se implementó que **el personal de la ASE (administrador o auditor) carga los XML que remite cada municipio**; el municipio no tiene acceso.
2. **Perfil "consulta" = Director de Auditoría (ACT-03).** Atiende y documenta alertas y coincidencias, y genera e imprime reportes de los municipios que tiene asignados. No carga XML, no ejecuta procesos generales, no administra usuarios, no consulta la bitácora ni tiene un apartado de reportes generados.
3. **Perfiles con acceso mayor al mínimo del modelado.** Donde el modelado lista solo algunos actores (por ejemplo, RF-31 solo para ACT-03), el sistema permite también a perfiles superiores consultar; nunca a uno inferior.
4. **Notificación (RF-26).** Es dentro del sistema: contador de alertas pendientes en el menú y en el Resumen, y aviso de accesos denegados para el administrador. No se envía correo ni mensajes; si la ASE lo requiere hay que definir el canal.
5. **Reportes (RF-28).** Se generan cuando el usuario lo pide; "semanal" y "mensual" son el tipo y el periodo por omisión (últimos 7 días / mes actual), no una programación automática. El reporte considera los **comprobantes recibidos en el periodo** (fecha de carga), las validaciones y alertas registradas en el periodo y las coincidencias de RFC cuyo mes de pago cae en el rango.
6. **Padrones (RF-13, RF-14).** Se arman con los CFDI del municipio **sin contar los cancelados ni los no localizados** en el SAT, y se recalculan al cargar y al validar.
7. **Cruce entre municipios (RF-17).** Mismo RFC con nómina en dos o más municipios durante el **mismo mes de pago**. Un indicio para revisar, no una irregularidad confirmada.
8. **Alertas de IA (RF-25).** Solo se alertan los comprobantes de riesgo **alto** (60 puntos o más). El modelo es no supervisado (reglas fiscales + detección de anomalías): sirve para priorizar, no dictamina.
9. **Estatus "No localizado".** Es el estado "No Encontrado" que devuelve el SAT.
10. **Catálogo de municipios.** 85 municipios con región y clave INEGI. **Cuatro municipios de creación reciente (Las Vigas, San Nicolás, Santa Cruz del Rincón y Ñuu Savi) no tienen clave INEGI cargada**: el administrador debe capturarla desde la pantalla Municipios con el dato oficial. La región de San Nicolás (Costa Chica) y Santa Cruz del Rincón (Montaña) se infirió de los conteos oficiales por región.

## Lo que NO se pudo probar en el entorno de desarrollo

- **El servicio real del SAT.** Las pruebas usan respuestas simuladas con el formato del servicio. Hay que probar con CFDI reales y conexión a internet.
- **Celery y Redis reales** (reintentos automáticos con espera creciente). Se probó la lógica y el comportamiento cuando Redis no responde; falta correr el *worker* en Docker con Redis.
- **Docker de desarrollo.** El compose de desarrollo se ejecutó y el sistema se verificó en contenedores. La configuración de producción (nginx, HTTPS, Gunicorn) sigue sin probarse.
- **Despliegue de producción** (`docker-compose.prod.yml`, nginx, HTTPS): sin probar.
- **Volúmenes reales de la ASE.** La prueba de rendimiento (`backend/scripts/prueba_rendimiento.py`) se corrió con datos sintéticos.
