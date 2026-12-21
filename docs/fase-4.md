# Flux · Fase 4 · Validación integral

21 de diciembre de 2026. Rama `test/integration` sobre [la fase 3](https://github.com/zhrdylan/Finanzas_personales/commit/f754cf3c96ac199a8fa6fc255c2deb849e9488ed). La versión candidata superó las pruebas locales. Queda pendiente comprobar el despliegue de esta versión con los servicios reales.

## Evidencia y alcance

| Comprobación | Resultado |
|---|---|
| Alembic con MySQL 9.6 local | De 0005 a 0006, de seis a ocho columnas y de una sesión de prueba sin revocar a cero. Alembic confirmó 0006 como revisión final. |
| Integridad tras la migración | Antes y después hubo 480 gastos por 6.446.640 COP y 120 ingresos por 1.570.560 COP. |
| Pytest | 16 pruebas aprobadas, cinco sin MySQL y once de integración. |
| Ruff, Bandit y Node | Ruff sin errores en app, api y tests. Bandit sin hallazgos ni errores en app y api. Sintaxis válida en los 25 módulos JS propios. |
| Navegador | Pasaron las cinco pruebas en Chromium 158, Firefox 153 y WebKit 26.5 con Playwright 1.62.0. |
| Accesibilidad automática | axe-core 4.14.1 no detectó infracciones de las reglas WCAG 2.0 y 2.1 A y AA seleccionadas en ocho vistas por dos temas y tres motores. Se requieren comprobaciones manuales para certificar accesibilidad. |

La prueba de TiDB Cloud fue manual. El propietario informó 0006, ocho columnas y cero sesiones sin revocar. Los conteos y sumas de movimientos anteriores corresponden únicamente a la base sintética local.

## Regresiones cubiertas

- Cookie HttpOnly, JWT en memoria, renovación concurrente, recarga, aviso de inactividad, continuación, vencimiento a los 15 minutos, límite absoluto, cierre entre pestañas y revocación por cambio de contraseña. Las pruebas adelantan el reloj del cliente o ajustan los vencimientos de las cuentas ficticias.
- Pérdida de conexión durante renovación y salida, reintento tras recuperar la red y cambio de cuenta sin arrastrar movimientos, avisos o el menú abierto. La preferencia de tema se conserva.
- Importes decimales, consulta por lotes, respaldo de tasas, panel combinado y separado, categorías, movimientos, metas y aportes. La segunda cuenta no recibe movimientos, categorías propias de la primera ni sus metas. Se comprueban exportaciones CSV y PDF.
- Acceso y registro, panel, movimientos, categorías, metas, análisis y perfil en claro y oscuro. Tema del sistema, recarga en oscuro y Storage deshabilitado. La barra se prueba entre 320 y 1.350 px, además del caso de saldo largo a 1.200 px.
- Los últimos movimientos no esperan al resumen. El saldo y los gráficos siguen disponibles si la analítica se retrasa o falla. Se verifica el reintento y que el acceso inicial no cargue módulos privados ni Chart.js.

Se corrigieron el menú que quedaba abierto al entrar con otra cuenta, la limpieza de avisos y la confirmación de contraseña. También se ajustaron contrastes, nombres accesibles, estados de listas y transiciones con movimiento reducido. La prueba de tema captura el modo inicial al finalizar el análisis del HTML y la prueba de sesiones deja terminar las peticiones iniciales antes de forzar una recarga.

## Rendimiento de los servicios

Medianas de cinco ejecuciones tras una de calentamiento, con 600 movimientos y 12 tasas almacenadas. El conteo SQL excluye autenticación, preferencias y HTTP.

| Panel | Tiempo local | Consultas SQL | Consultas de tasas |
|---|---:|---:|---:|
| Base COP | 4,85 ms | 1 | 0 |
| Base USD | 7,12 ms | 2 | 1 |
| Completo COP | 222,34 ms | 3 | 0 |
| Completo USD | 218,99 ms | 5 | 2 |

## Reproducción local

Usar el [laboratorio de la fase 2.2](fase-2-2.md), la raíz en PYTHONPATH y una base desechable fluxlab en 127.0.0.1:33619. Las pruebas crean cuentas y alteran datos de prueba. No usar credenciales ni una base de producción. Para repetir la prueba de actualización, sembrar los movimientos en 0005 antes de actualizar el esquema. Para ejecutar las suites preparar la cuenta fluxlab con LAB_PASSWORD, las 12 tasas históricas y la revisión 0006. El límite de login ampliado solo se utiliza en el laboratorio.

Instalar las herramientas en un entorno de pruebas independiente de las dependencias de producción. En Bash desde la raíz del repositorio se pueden ejecutar los siguientes comandos.

```bash
python -m pip install -r requirements.txt
python -m pip install pytest==9.2.0 pytest-asyncio==1.5.0 ruff==0.17.8 bandit==1.9.4 playwright==1.62.0
python -m playwright install chromium firefox webkit
npm install --prefix "$PWD/.venv/qa" axe-core@4.14.1
export AXE_PATH="$PWD/.venv/qa/node_modules/axe-core/axe.min.js"
export PYTHONPATH="$PWD"
python -m alembic current --check-heads
python -m pytest -q
ruff check app api tests
python -m bandit -c pyproject.toml -r app api
python tests/backend_lab.py
python -m uvicorn api.index:app --host 127.0.0.1 --port 8123
```

En otra terminal con el mismo entorno y el servidor activo, ejecutar las cinco suites para cada motor instalado. Los scripts individuales también admiten CHROME_PATH para indicar el ejecutable local de Chromium.

```bash
python - <<'PY'
from runpy import run_path
from playwright.sync_api import sync_playwright

suites = [
    ("browser_theme", "run"),
    ("browser_accounts", "run"),
    ("browser_sessions", "test_flow"),
    ("frontend_lab", "check"),
    ("browser_accessibility", "run"),
]
with sync_playwright() as pw:
    for engine in (pw.chromium, pw.firefox, pw.webkit):
        browser = engine.launch()
        try:
            for module, function in suites:
                print(engine.name, module)
                run_path(f"tests/{module}.py")[function](browser)
        finally:
            browser.close()
PY
```

## Vercel y paso a la fase 5

La producción consultada seguía en [main 48bfbdf](https://github.com/zhrdylan/Finanzas_personales/commit/48bfbdf47843d10819905ceb6a3b5e95839b77a8). La raíz, la ruta de salud y la configuración pública de Google devolvieron 200. El perfil sin credenciales devolvió 401. Vercel no informó errores de ejecución en las 24 horas consultadas. La ruta de salud solo devuelve estado y versión.

Las variables de conexión y sesión del proyecto están configuradas para producción. No se copiaron secretos a Preview ni se ejecutaron pruebas de escritura en producción. La autenticación de Google en las pruebas de API usa credenciales simuladas. WebKit en Linux no sustituye una prueba en un iPhone real.

Para la fase 5, revisar la diferencia con main, confirmar el respaldo de TiDB y coordinar el cambio de API y frontend juntos. Validar que Vercel publique el commit aprobado, comprobar el ingreso por contraseña y Google, la restauración de sesión, el panel, los temas y la salida con una cuenta de prueba. Revisar errores y latencia reales. Véase el procedimiento de [reversión de sesiones](sesiones.md).
