# Flux · Fase 3 · Apariencia

La opción **Sistema** sigue la preferencia del dispositivo en tiempo real. **Claro** y **Oscuro** mantienen el tema elegido aunque cambie el sistema. El selector está en la esquina superior derecha de la tarjeta de acceso y registro, junto a la campana en la barra superior y en **Perfil → Preferencias → Apariencia**.

## Las seis fases

| Fase | Alcance | Estado al cerrar la fase 3 |
|---|---|---|
| 0 | Auditoría y mediciones iniciales | [Línea base](fase-0-rendimiento.md) |
| 1 | Seguridad, sesiones y Storage | [Implementada](sesiones.md). Configuración de producción pendiente |
| 2 | Optimización del panel, frontend y backend | [Frontend](fase-2-1.md) y [backend](fase-2-2.md) implementados |
| 3 | Modo oscuro | Implementado sobre [la fase 2.2](https://github.com/zhrdylan/Finanzas_personales/commit/6b179b0520d81a8cb6d8d08ad05031958a83e409) |
| 4 | Pruebas y validación integral | Pendiente |
| 5 | Estrategia de GitHub | Pendiente |

## Ajuste visual posterior al despliegue

El selector muestra un menú con iconos, nombre de cada modo y una marca de selección. Se abre con clic, Enter o flechas, permite navegar con flechas, Inicio y Fin, y se cierra con Escape o al salir del control. La misma preferencia se conserva en Storage y se sincroniza entre pestañas. El botón para mostrar u ocultar contraseñas tiene un icono actualizado, mayor área de interacción y estilos para ambos temas.

## Almacenamiento y carga

- La clave local `flux.theme` solo admite `light`, `dark` o `system`. Si falta o tiene otro valor se usa Sistema. La preferencia corresponde al navegador y se conserva al salir de la cuenta. Las pestañas del mismo origen se sincronizan al cambiarla.
- Si el navegador impide leer o escribir en localStorage, el tema se puede cambiar en la página abierta. Al recargar podría perderse la selección. El selector no envía preferencias al servidor ni modifica credenciales o datos financieros.
- El servidor incluye el código estático de `core/tema.js` en la cabecera antes de la hoja de estilos. El tema se aplica antes del arranque de la aplicación y no requiere otra petición. Reiniciar el proceso local al editar este archivo, el HTML o los estilos.
- Las variables de `tokens.css` alimentan también los gráficos. Al cambiar de tema se actualizan los gráficos visibles sin consultar movimientos ni volver a cargar Chart.js. Se conservan los colores elegidos para las categorías.
- Esta fase no añade dependencias, migraciones ni variables de entorno.

## Cómo verificar

Usar el [laboratorio local de la fase 2.2](fase-2-2.md) con su cuenta ficticia, LAB_PASSWORD y Chromium. Con el servidor en 127.0.0.1:8123 ejecutar desde la raíz del proyecto los siguientes comandos.

```bash
python tests/browser_theme.py
python tests/frontend_lab.py
python tests/browser_sessions.py
python -m unittest discover -s tests
```

La prueba de apariencia comprueba el tema inicial al finalizar el análisis del HTML, antes de montar la primera vista. Cubre cambios del sistema, recarga, sincronización entre pestañas, almacenamiento bloqueado o inválido, el formulario de movimiento, perfil y gráficos. Comprueba que no se superpongan el mes y el selector en cinco anchos entre 320 y 1.350 px y que un saldo largo quepa a 1.200 px. La prueba revisa también los límites del menú, navegación mediante teclado y el botón de contraseña.

Las pruebas locales de esta fase usan Chromium y datos sintéticos. La validación integral en otros navegadores y en el entorno de despliegue sigue pendiente.
