# Sesiones de Flux

La SPA y la API se sirven desde el mismo origen. Cada inicio por contraseña o Google crea una sesión. La API comprueba el usuario, el identificador de sesión firmado en el JWT, la revocación y ambos vencimientos en cada acceso protegido.

| Control | Valor de referencia | Comportamiento |
|---|---|---|
| Acceso | 10 minutos | JWT en memoria, limitado también por el vencimiento absoluto |
| Inactividad | 15 minutos | MySQL registra la última interacción comunicada por el cliente |
| Aviso | 60 segundos antes | Continuar actualiza la actividad. Al llegar al límite absoluto se exige otro login |
| Sesión normal | Hasta 8 horas | Cookie de sesión sin Max-Age |
| Recordarme | Hasta 7 días | Cookie persistente por el tiempo restante, con la misma regla de inactividad |

La SPA elimina las antiguas claves `flux.tokens` y `flux.usuario` al arrancar. Conserva las preferencias visuales. No guarda credenciales o perfiles en Web Storage. La cookie `flux_refresh` es HttpOnly y SameSite=Strict, sin Domain y con ruta `/api/v1/auth`. Usa Secure salvo en HTTP de desarrollo sobre localhost o la interfaz de bucle local. El servidor solo almacena el hash de la credencial opaca.

## Contrato HTTP

Enviar `X-Flux-CSRF: 1` desde el mismo origen al iniciar sesión, renovar, registrar actividad y cerrar sesión. El servidor comprueba Origin y Sec-Fetch-Site cuando están presentes. La cabecera requiere una solicitud no simple y queda fuera de la lista de cabeceras CORS permitidas a otros orígenes. Mantener esa restricción. Los clientes que antes leían refresh_token del JSON deben actualizarse junto con el backend. El flujo automático de autorización OAuth de Swagger puede requerir un cliente que agregue la cabecera.

| Ruta relativa a /api/v1 | Entrada y resultado |
|---|---|
| POST /auth/login | Formulario con username, password y recordarme opcional |
| POST /auth/google | JSON con id_token y recordarme opcional |
| POST /auth/refresh | Cookie, sin cuerpo. Rota la credencial bajo bloqueo de fila y conserva el id y los plazos |
| POST /auth/actividad | Cookie y X-Flux-Session con el session_id. Solo amplía la inactividad si sigue vigente |
| POST /auth/logout | Revoca la sesión de la cookie y la elimina |
| POST /auth/logout-todos | Bearer vigente. Revoca todas las sesiones de la cuenta |
| PATCH /usuarios/me/password | Bearer y contraseña actual. Revoca todas las sesiones después del cambio |

El login y la renovación devuelven access_token, token_type, usuario y los campos session_id, idle_in y absolute_in. Los dos últimos se expresan en segundos. Una pestaña que ya conoce su sesión envía X-Flux-Session también al renovar y salir. La restauración inicial obtiene el perfil desde la renovación. Una respuesta 401 al abrir la aplicación sin cookie indica que se debe mostrar el login.

Las señales de teclado, puntero y desplazamiento se agrupan en intervalos de 15 segundos. La última interacción registrada puede preceder a la última acción local en ese intervalo. Un refresco automático, una descarga y una pestaña abierta por sí solos no mantienen la sesión. Las pestañas modernas coordinan las operaciones con Web Locks y comunican cambios por BroadcastChannel sin transferir tokens. Sin esas API permanece el control de MySQL, pero puede requerirse volver a iniciar sesión ante una carrera. Otros dispositivos detectan la revocación en la siguiente solicitud protegida.

El cliente reintenta una vez tras un 401. Los errores de red o 5xx no revocan la sesión. Un cierre sin conexión muestra un error y debe reintentarse. El servidor mantiene los límites de tiempo aunque el navegador quede suspendido.

## Despliegue y reversión

1. Revisar las variables ya definidas. Un entorno anterior puede fijar ACCESS_TOKEN_EXPIRE_MINUTES en 30. Para esta política usar 10, SESSION_IDLE_MINUTES=15, SESSION_MAX_HOURS=8 y REFRESH_TOKEN_EXPIRE_DAYS=7.
2. Coordinar una ventana sin tráfico del cliente antiguo. Con respaldo de MySQL, ejecutar `python -m alembic upgrade head` y comprobar `python -m alembic current`. La revisión 0006 añade ultima_actividad y recordarme a refresh_tokens y revoca las sesiones existentes. Los usuarios deberán autenticarse de nuevo.
3. Publicar API y SPA juntas por HTTPS. Verificar el origen del proxy y las cookies con una cuenta de prueba. No registrar tokens ni cabeceras de autorización.
4. Para revertir, detener el tráfico, ejecutar `python -m alembic downgrade 0005` desde esta versión y restituir el código anterior. Los cierres de sesión no se revierten.

## Pruebas aisladas

Usar Python 3.12 con las dependencias de requirements.txt y una base MySQL 9.6 local desechable llamada fluxlab en 127.0.0.1. Configurar DATABASE_URL y una SECRET_KEY exclusiva del laboratorio, sin Google real. Ejecutar desde la raíz con los tiempos predeterminados.

```bash
python -m alembic upgrade head
python -m unittest discover -s tests -p 'test_sessions.py'
python -m pip install playwright==1.62.0
python -m playwright install chromium
python -m uvicorn app.main:app --host 127.0.0.1 --port 8123
```

Con el servidor activo ejecutar `python tests/browser_sessions.py` en otra terminal. CHROME_PATH permite especificar un Chromium ya instalado. Las pruebas crean usuarios sintéticos. El test de Google simula las credenciales ya verificadas. La prueba de navegador adelanta el reloj del cliente y las pruebas de API modifican los tiempos del laboratorio para verificar los límites del servidor.

La comparación de Alembic también detectó diferencias de índices ya presentes en 0005 sobre movimientos.usuario_id y usuarios.google_sub. No aplicar una migración autogenerada para esas diferencias como parte de esta fase.

Referencias consultadas en [FastAPI](https://fastapi.tiangolo.com/reference/response/), [MDN](https://developer.mozilla.org/en-US/docs/Web/API/LockManager/request), [SQLAlchemy](https://docs.sqlalchemy.org/en/20/core/selectable.html), [OWASP sobre sesiones](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html) y [OWASP sobre CSRF](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html).
