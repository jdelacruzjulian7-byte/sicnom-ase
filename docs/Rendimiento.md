# Prueba de rendimiento (actividad 21 del cronograma)

Script: `backend/scripts/prueba_rendimiento.py` (ver README para ejecutarlo en tu equipo).

## Resultado de referencia

Corrida en el entorno de desarrollo del sistema (una sola máquina, PostgreSQL 16 en la misma máquina, SAT **simulado**, datos **sintéticos**):

**Volumen:** 85 municipios, **19,550 CFDI** (17,000 de nómina y 2,550 de proveedores), 170 cargas de hasta 500 archivos.
Quedaron 17,000 empleados y 2,550 proveedores en padrón.

| Etapa | Tiempo |
|---|---|
| Carga de XML (lectura, validación de estructura, guardado y padrón) | 24 s (≈ 800 CFDI/s) |
| Validación de todas las cargas (con SAT simulado) | 58 s (≈ 340 CFDI/s) |
| Reconstrucción de padrones de todo el estado | 6.8 s |
| Cruces de RFC (entre municipios y empleado–proveedor) + alertas | 7.1 s |
| Análisis de riesgo de todos los comprobantes | 2.7 s |

| Consulta (mediana de 5 llamadas) | Tiempo |
|---|---|
| Resumen general | 25 ms |
| Comprobantes de un municipio / búsqueda por RFC | 7 ms / 8 ms |
| Padrón de empleados de un municipio / búsqueda por texto | 7 ms / 51 ms |
| Cruces, alertas, riesgo alto, bitácora | 4 a 7 ms |

| Reporte | Tiempo | Tamaño |
|---|---|---|
| PDF de un municipio | 0.2 s | 20 KB |
| Excel de un municipio | 0.1 s | 36 KB |
| PDF de todo el estado | 1.8 s | 20 KB |
| Excel de todo el estado | 8.1 s | 2 MB |

## Qué se corrigió gracias a esta prueba

El análisis de riesgo cargaba **todos** los CFDI de la base después de **cada** carga, así que el costo crecía al cuadrado con el
volumen (30 s solo para validar 4,600 CFDI). Ahora trabaja por bloques solo con el municipio afectado, obtiene el contexto con
agregados SQL indexados y reutiliza el modelo estadístico (se ajusta con una muestra y se rehace solo si la base cambia más de 25 %).
Con el mismo volumen la validación bajó de 30 s a 10 s y los resultados del análisis fueron idénticos.

## Cómo interpretarlo (importante)

- Son datos sintéticos y una sola máquina: **no son una garantía** para la ASE. El volumen real (85 municipios × miles de empleados ×
  decenas de quincenas al año) puede ser de cientos de miles a millones de CFDI. Corre el script con ese orden de magnitud en el
  servidor de la ASE antes de la puesta en marcha y documenta tus propios números en el reporte de residencia.
- La validación real ante el SAT será mucho más lenta que la simulada: depende de la respuesta del servicio del SAT, no del sistema.
  Por eso corre en segundo plano (Celery) y se pueden agregar varios *workers*.
- Con millones de comprobantes habrá que revisar la búsqueda por texto en padrones (hoy 51 ms con 17,000 empleados; conviene un
  índice de trigramas de PostgreSQL) y considerar tablas particionadas por periodo.
