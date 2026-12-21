# Flux · Fase 2.2 · Rendimiento del backend

Comparación local del 21 de diciembre de 2026 con la [fase 2.1](https://github.com/zhrdylan/Finanzas_personales/commit/d29fc69b39e19aba631d79bc112e9b0cc3eebdc2). [Muestras y conteos SQL](fase-2-2.json).

## Resultados

Medianas en milisegundos con MySQL 9.6 local, 600 movimientos ficticios en COP durante 12 meses y 12 tasas sintéticas COP → USD ya almacenadas. SQL cuenta las sentencias ejecutadas en el servicio. Excluye autenticación, preferencias y transporte HTTP.

| Servicio | SQL antes | SQL ahora | Tiempo antes | Tiempo ahora |
|---|---:|---:|---:|---:|
| Panel completo COP | 6 | 3 | 208,13 | 223,89 |
| Panel completo USD | 1.476 | 5 | 1.084,84 | 214,44 |
| Panel base COP | — | 1 | — | 6,80 |
| Panel base USD | — | 2 | — | 6,20 |

| Medición | Antes | Ahora |
|---|---:|---:|
| Enviar credenciales hasta el saldo en COP | 575 | 368 |
| Fin del login hasta el saldo en COP | 298 | 58 |
| Fin del login hasta cinco movimientos | 51 | 51 |
| Recarga autenticada hasta cinco movimientos | 64 | 85 |
| Importar app.main en un proceso nuevo | 2.109 | 862 |

El saldo se muestra antes. El panel completo en COP y las filas tras recargar tardaron algo más en esta muestra. Se difiere el coste de cargar Pandas y scikit-learn. La primera ejecución del servicio completo en COP pasó de 373 a 1.395 ms, sin contar el arranque. El panel base inicial tardó 9 ms. Las mediciones locales de importación no representan un arranque en Vercel. Tampoco se midieron latencia de TiDB Cloud, carga concurrente ni tiempos del proveedor externo.

## Cambios

- `GET /api/v1/panel/base` reúne el mes seleccionado y los últimos seis meses en una consulta acotada por usuario y fecha. Los gráficos suman importes Decimal. El selector de mes solo cambia el resumen y las categorías.
- `GET /api/v1/panel/analitica` reutiliza el historial para los dos modelos. El navegador solicita el análisis después de actualizar el saldo. Puede reintentar un fallo de análisis sin perder los totales. Se mantienen `/panel/completo` y las rutas individuales. Cada petición privada valida la sesión y devuelve `Cache-Control: no-store`.
- Las tasas se consultan por par en grupos de hasta 500 fechas. En USD las consultas de tasas del panel completo pasaron de 1.470 a 2. Si faltan tasas exactas se consulta al proveedor por fecha en orden ascendente, con respaldo histórico y error 503 si no hay tasa válida. En ese caso se pueden necesitar más consultas. Se conserva la fecha efectiva, el orden de las filas y el redondeo individual antes de sumar.
- Los modelos y los generadores CSV y PDF se cargan bajo demanda. Se ejecutan en un hilo con datos ya leídos, sin compartir la sesión SQLAlchemy. No se persisten datos nuevos en el navegador. Esta fase no añade dependencias, migraciones ni variables de entorno.

## Verificación

1. Preparar una instancia local desechable como en la [fase 0](https://github.com/zhrdylan/Finanzas_personales/blob/chore/performance-baseline/docs/fase-0-rendimiento.md), con el esquema hasta 0006 y la cuenta de laboratorio. Sembrar una sola vez con panel.py sobre 2.1. Mantener la misma base para ambas versiones y la raíz del proyecto en PYTHONPATH.
2. Ejecutar `python tests/backend_lab.py` sobre 2.2. Se registran seis ejecuciones de cada combinación. Usar las corridas 1 a 5 para las medianas. En la comparación se validó la respuesta completa de cada moneda contra la de 2.1 con el modelo Pydantic, incluidos importes, predicción y anomalías.
3. Ejecutar `python -m unittest discover -s tests` y seguir el [procedimiento del navegador de 2.1](fase-2-1.md). Con Uvicorn local en el puerto 8123 ejecutar `python tests/frontend_lab.py` y `python tests/browser_sessions.py`. Se probaron además directamente por HTTP los rechazos sin sesión, las rutas individuales, la igualdad del panel completo con sus dos partes y las descargas de CSV y PDF.
4. Medir tres veces por versión en procesos nuevos con `python -X importtime -c 'import app.main'`. Leer el tiempo acumulado de app.main y convertir microsegundos a milisegundos.
