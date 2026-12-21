# Fase 2.1 · Carga del frontend

Comparación local con [la fase 1](https://github.com/zhrdylan/Finanzas_personales/commit/1e895c8826963ca9cd2b2e397f4800d2a377b653) el 21 de diciembre de 2026. Se mantuvieron la autenticación, MySQL 9.6, las cinco filas visibles y el historial sintético de 600 movimientos en COP. [Muestras](fase-2-1.json).

| Mediana | Fase 1 | Fase 2.1 |
|---|---:|---:|
| Lighthouse móvil, rendimiento | 84 | 100 |
| LCP simulado | 4.236 ms | 1.284 ms |
| Solicitudes iniciales | 50 | 18 |
| Bytes transferidos | 472.794 | 50.735 |
| Formulario en el DOM | 117 ms | 68 ms |
| Desde enviar hasta ver cinco filas | 636 ms | 373 ms |
| Desde terminar el login hasta ver cinco filas | 340 ms | 60 ms |
| Recarga autenticada hasta cinco filas | 326 ms | 72 ms |
| Desde enviar hasta ver el saldo | 622 ms | 618 ms |

Las cinco filas ya no esperan las predicciones ni los gráficos. El resumen mensual sigue dependiendo de panel/completo. La diferencia de 4 ms en el saldo queda dentro de la variación esperable. La fase 2.2 deberá medir este indicador y la conversión de moneda por separado.

Se precargan módulos compartidos y se solicita cada vista privada al abrirla. El CSS conserva el orden anterior. El logo WebP de 168 px pesa 5.200 bytes y el icono de 48 px pesa 2.992 bytes. Los originales se conservan. Solo los tres recursos públicos con huella en la URL reciben caché inmutable. No se persisten datos financieros. Los cambios de mes cancelan el resumen anterior y conservan los recientes globales. La cancelación del navegador no garantiza que el servidor haya detenido su trabajo.

## Reproducción

1. Usar los scripts de [fase 0](https://github.com/zhrdylan/Finanzas_personales/tree/chore/performance-baseline/tools/performance) con una copia de la versión evaluada, base desechable fluxlab, migraciones hasta 0006 y las variables de laboratorio de aquella fase. Ejecutar panel.py una sola vez para sembrar el historial. Usar el mismo LAB_PASSWORD en las pruebas. Servir con Uvicorn en 127.0.0.1:8123, sin Google y con LOGIN_RATE_LIMIT=60/minute únicamente en laboratorio.
2. Ejecutar tres veces Lighthouse 13.9.1 con Chromium 158, perfil móvil predeterminado y caché vacía sobre la raíz local. Comparar las medianas de las tres trazas por versión. Todas incluyen el 401 previsto de la restauración inicial sin cookie. Estos resultados no predicen el rendimiento real en Vercel.
3. Ejecutar browser_lab.py de la fase 0 con Playwright 1.62.0. Al recopilar errores HTTP excluir únicamente el 401 de /auth/refresh sin cookie inicial. Usar las corridas 1 a 5, excluyendo la 0 de calentamiento y la 6 de control. El navegador mide cambios del DOM en 390 × 844 sin limitar la red, aparte de la simulación de Lighthouse.
4. Para la versión optimizada ejecutar `python tests/frontend_lab.py` y `python tests/browser_sessions.py`. La primera prueba pausa el resumen hasta ver las filas, comprueba los gráficos y las rutas, simula una respuesta 503 y reintenta. La segunda verifica la sesión en dos pestañas. Ambas requieren el servidor local de pruebas.
