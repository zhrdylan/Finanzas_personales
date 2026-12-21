# Flux · Fase 0 · Rendimiento

21 de diciembre de 2026 · Base [48bfbdf](https://github.com/zhrdylan/Finanzas_personales/commit/48bfbdf47843d10819905ceb6a3b5e95839b77a8) · [Muestras en JSON](phase0.json)

La demo de producción y la rama main coincidían al iniciar la prueba. La auditoría cubre el login público en Vercel y el flujo autenticado en un laboratorio local con MySQL 9.6. Los datos financieros, la cuenta y las tasas del laboratorio son ficticios. No se cambió la aplicación.

## Decisiones para las siguientes fases

1. **Reducir las consultas de tasas.** Con 600 movimientos denominados en COP, mostrar USD multiplicó por 4,7 el tiempo del servicio incluso con todas las tasas en MySQL. Consultar por lotes o reutilizar en cada petición el resultado por moneda de origen, destino y fecha. Verificar redondeo, fines de semana y ausencia de tasa. Comparar importes con los originales.
2. **Adelantar el saldo y los recientes.** El panel espera el cálculo de anomalías. Medir la carga de indicadores y recientes en paralelo con los análisis diferidos. Evitar repetir consultas al dividir la respuesta. Mantener la validación de sesión antes de exponer datos.
3. **Reducir el coste del login.** Evitar el montaje doble, servir una versión pequeña del logo, diferir Chart.js y los módulos de vistas privadas. Probar que el login de Google sigue funcionando. Medir primero recursos estáticos versionados en CDN, sin cachear respuestas financieras ni credenciales.
4. **Revisar el arranque.** Verificar con telemetría de funciones si servir recursos estáticos fuera de Python e importar el motor de análisis bajo demanda mejora el primer acceso sin trasladar una espera excesiva al panel.

Estas son recomendaciones. No se aplicaron optimizaciones ni cambios de sesión o tema.

## Login público

Medianas de tres navegaciones móviles de Lighthouse 13.9.1 con Chromium 158 y perfil limpio, entrando por la raíz. Se usó el proxy de la red de pruebas con excepción de certificado en el navegador desechable para la URL pública, sin autenticación. Las tres navegaciones llegaron a la vista de login. Una fuente externa quedó sin completar en cada traza. Las 49 solicitudes propias respondieron 200.

| Métrica | Vercel | Local sin Google |
|---|---:|---:|
| Rendimiento | 89/100 | 85/100 |
| FCP simulado | 1.499 ms | 1.987 ms |
| LCP simulado | 1.975 ms | 4.132 ms |
| CLS | 0,0974 | 0 |
| Solicitudes en la traza | 55 | 49 |

En Vercel las puntuaciones fueron 87, 89 y 94. El LCP observado antes de la simulación osciló entre 2.392 y 6.031 ms, con mediana de 4.831 ms. El Speed Index simulado tuvo mediana de 8.011 ms. Las condiciones de red y los recursos de Google difieren entre entornos. No usar estas cifras para inferir la experiencia de todos los usuarios o comparar proveedores. Faltan INP y percentiles de campo. El objetivo de 90 puntos sigue pendiente.

### Qué se descarga

Los 49 recursos propios sumaron 739.957 bytes descomprimidos en la demo y 461.641 bytes transferidos en la corrida mediana por volumen. Incluyen 21 hojas CSS (59.843 bytes), 24 scripts (337.827 bytes), el HTML, un PNG y dos consultas a la configuración de Google. Los bytes de la siguiente tabla son descomprimidos.

| Recurso | Bytes | Evidencia |
|---|---:|---|
| logo-icon.png | 312.879 | Se muestra a 56 × 56 en el login |
| chart.umd.js | 205.615 | Script global antes de app.js |
| favicon.ico | 268.286 | Tamaño en disco, excluido de las trazas |

El PNG y Chart.js representan el 70 % del peso propio descomprimido. El router importa las vistas privadas al arrancar. Al abrir `/`, las seis corridas de navegador local solicitaron dos veces `/api/v1/auth/google/config`. Con `/#/login` se solicitó una vez. Se observó también la duplicación en las tres trazas públicas. Revisar [iniciarRouter](../app/static/js/core/router.js), donde coinciden el cambio inicial de hash, su listener y la llamada explícita a renderizar. La petición de mapa de fuentes de Chart.js dio 404 durante la inspección local de Lighthouse, fuera del recuento normal.

### Caché y arranque

GET de tokens.css?v=2.0, app.js?v=2.4, chart.umd.js y logo-icon.png devolvieron ETag, `public, max-age=0, must-revalidate`, edad 0 y `x-vercel-cache: MISS`. CSS y JS llegaron con gzip. Es una muestra puntual. Para prolongar la caché de estáticos hay que versionar también las importaciones internas y verificar la actualización al desplegar.

En una muestra de 100 entradas de funciones de producción aparecieron siete mensajes de inicio de la aplicación asociados a rutas CSS y JS. [app/main.py](../app/main.py) monta los estáticos y verifica MySQL al inicio. Los registros no permiten determinar la frecuencia ni los milisegundos de arranque en frío por petición. Un MISS aislado tampoco los mide.

En tres procesos locales nuevos, la importación acumulada de app.main tuvo mediana de 2.116 ms. El motor de análisis acumuló 1.220 ms, incluyendo pandas y sklearn.ensemble. Son tiempos anidados, sin el arranque del servidor ni la conexión inicial. Falta correlacionar duración de inicialización e invocación en Vercel.

## Panel autenticado

Playwright 1.62.0, Chromium móvil de 390 × 844, sin limitación de red, servidor local y base ya iniciados. Cada visita usa un contexto limpio y login real por contraseña con una cuenta de laboratorio. Medianas de cinco repeticiones tras una de calentamiento. Los hitos de interfaz miden cambios del DOM, no el final de las animaciones.

| Desde | Hasta | Mediana |
|---|---|---:|
| Navegación | Formulario en el DOM | 106 ms |
| Envío de formulario | Saldo en el DOM | 616 ms |
| Envío de formulario | Cinco filas recientes | 632 ms |
| Fin de respuesta de login | Cinco filas recientes | 361 ms |
| Recarga con sesión válida | Cinco filas recientes | 308 ms |

En la entrada por contraseña, las medianas HTTP fueron 270 ms para login, 292 ms para panel/completo y 8 ms para movimientos. [panel.js](../app/static/js/modules/dashboard/panel.js) espera el panel antes de pedir recientes. Al recargar se antepone usuarios/me. No se detectó una segunda llamada automática de anomalías al abrir el panel. La campana consulta bajo demanda.

Como criterio reproducible para la mejora del 40 %, usar el intervalo desde fin de login hasta cinco filas, de 361 a **216,6 ms o menos** bajo la misma metodología. Vigilar también el tiempo hasta el saldo y el total desde el envío, para evitar desplazar la demora.

### Servicio y base de datos

[panel_completo](../app/modules/dashboard/service.py) ejecuta resumen, categorías, evolución, predicción y anomalías en secuencia. Se contó cada sentencia del servicio mediante SQLAlchemy, sin HTTP, autenticación ni consulta de preferencias. El historial incluye 12 meses con 40 gastos y 10 ingresos por mes, todos del primer día, y tasas precargadas. Cada escenario tuvo un calentamiento y cinco mediciones.

| Visualización | Mediana | Sentencias | Consultas de tasas |
|---|---:|---:|---:|
| COP | 238,28 ms | 6 | 0 |
| USD | 1.129,44 ms | 1.476 | 1.470 |

El [servicio de tasas](../app/modules/exchange_rates/service.py) evita SQL si coinciden las monedas. Para USD consulta por cada conversión aunque la tasa exista en MySQL. Se procesaron 50 filas de resumen, 40 de categorías, 300 de evolución, 480 de predicción y 600 de anomalías. Las 1.470 búsquedas corresponden a solo 12 fechas distintas. Una segunda base recién migrada reprodujo los recuentos. No se midió el proveedor externo.

EXPLAIN local usó ix_movimientos_usuario_fecha en el rango mensual. El historial de gastos ordenado por fecha hizo un recorrido completo y una ordenación con un único usuario y 600 filas. Repetir con varios usuarios antes de proponer índices. La tabla de tasas ya tiene una clave única por par y fecha.

Con los datos ya en memoria, [motor.py](../app/modules/analysis/motor.py) tardó 5,20 ms en la predicción y 201,32 ms en anomalías con IsolationForest, medianas de cinco repeticiones. Los tiempos aislados no deben sumarse a los del servicio, que ya incluyen ambos cálculos.

## Reproducción

Usar un entorno virtual de Python 3.12 y una instancia local **desechable** de MySQL 9.6 en 127.0.0.1:33619 con la base fluxlab recién creada y vacía. No apuntar a producción ni reutilizar una cuenta real. Ejecutar desde la raíz, en Bash. Definir LAB_DB_URL con la URL local del laboratorio y un usuario limitado a fluxlab. El formato es `mysql+aiomysql://usuario:clave@127.0.0.1:33619/fluxlab`. Usar un entorno sin .env heredado y sin credenciales Google.

```bash
python -m pip install -r requirements.txt
python -m pip install playwright==1.62.0
export PYTHONPATH="$PWD"
export DATABASE_URL="${LAB_DB_URL:?Define la URL de la base local desechable}"
export SECRET_KEY="$(openssl rand -hex 36)"
export LAB_PASSWORD="$(openssl rand -hex 18)"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export LOGIN_RATE_LIMIT=60/minute GOOGLE_CLIENT_ID=""
export CHROME_PATH="$(command -v chromium)"
python -m alembic upgrade head
python tools/performance/panel.py
python tools/performance/analysis_lab.py
for i in 1 2 3; do python -X importtime -c 'import app.main' 2> "imports-$i.log"; done
python -m uvicorn app.main:app --host 127.0.0.1 --port 8123 &
api_pid=$!
curl -fsS --retry 10 --retry-connrefused --retry-delay 1 http://127.0.0.1:8123/ -o /dev/null
python tools/performance/browser_lab.py
# Mantener el servidor activo para las pruebas locales de Lighthouse.
```

El primer script crea la cuenta sintética y confirma los registros. Se detiene ante una base con usuarios. Para repetir la siembra usar otra instancia limpia. El límite de login ampliado es exclusivo del laboratorio. El JSON guarda tiempos en ms y cada entrada de api contiene ruta, inicio y duración. Excluir la corrida 0 de cada serie y usar la 6 del navegador solo como control del hash. Eliminar el laboratorio desechable al finalizar.

Para Lighthouse repetir tres veces con el servidor activo y tres con la raíz pública, usando Chromium 158, sin sesiones ni cookies previas. Sustituir la URL y el nombre de salida en cada corrida.

```bash
npx --yes lighthouse@13.9.1 http://127.0.0.1:8123/ --only-categories=performance --chrome-flags="--headless" --output=json --output-path=login-1.json
```

Detener Uvicorn al terminar con `kill "$api_pid"`.

Referencias para repetir la auditoría incluyen [Lighthouse](https://developer.chrome.com/docs/lighthouse/performance/performance-scoring), [Web Vitals](https://web.dev/articles/vitals), [Resource Timing](https://developer.mozilla.org/en-US/docs/Web/API/PerformanceResourceTiming/decodedBodySize), [Playwright](https://playwright.dev/python/docs/intro) y [observabilidad en Vercel](https://vercel.com/docs/observability/insights).
