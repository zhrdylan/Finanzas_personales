/**
 * Vista de autenticación: iniciar sesión / crear cuenta (pestañas).
 * Diseño del prototipo: tarjeta centrada, logo con gradiente y conmutador.
 *
 * NOTA: NO existe acceso de demostración ni autenticación automática;
 * el único camino es registrarse o iniciar sesión con credenciales reales.
 */

import { api } from "../../services/endpoints.js";
import { navegar } from "../../core/router.js";
import { pintarIconos } from "../../utils/dom.js";
import { alertaFormulario, limpiarErrorEnEntrada, validarFormulario } from "../../utils/formularios.js";
import { toast } from "../../utils/ui.js";
import { instalarOjitos } from "../../utils/clave.js";

/** Marca la pestaña activa y alterna los formularios (y su bloque de Google). */
function alternarPestana(raiz, esRegistro) {
  for (const pestana of raiz.querySelectorAll('[role="tab"]')) {
    const activa = (pestana.id === "tab-registro") === esRegistro;
    pestana.setAttribute("aria-selected", String(activa));
    pestana.tabIndex = activa ? 0 : -1;
    raiz.querySelector(`#${pestana.getAttribute("aria-controls")}`).hidden = !activa;
  }
  // Cada bloque de Google acompaña a su formulario (solo uno visible a la vez).
  // Antes de que GIS termine de cargar, ambos quedan ocultos.
  const googleListo = raiz.dataset.googleListo === "1";
  raiz.querySelector("#google-bloque-login").hidden = esRegistro || !googleListo;
  raiz.querySelector("#google-bloque-registro").hidden = !esRegistro || !googleListo;
}

/** Carga el script de Google Identity Services una sola vez. */
let scriptGoogleEnCurso = null;

function cargarScriptGoogle() {
  if (window.google?.accounts?.id) return Promise.resolve();
  if (!scriptGoogleEnCurso) {
    scriptGoogleEnCurso = new Promise((resolver, rechazar) => {
      const script = document.createElement("script");
      script.src = "https://accounts.google.com/gsi/client";
      script.async = true;
      script.defer = true;
      script.onload = () => resolver();
      script.onerror = () => rechazar(new Error("No se pudo cargar Google"));
      document.head.append(script);
    }).catch((error) => { scriptGoogleEnCurso = null; throw error; });
  }
  return scriptGoogleEnCurso;
}

/** Muestra el error de Google en el bloque visible (login o registro). */
function mostrarErrorGoogle(raiz, mensaje) {
  for (const id of ["google-alerta-login", "google-alerta-registro"]) {
    const alerta = raiz.querySelector(`#${id}`);
    if (!alerta) continue;
    alerta.textContent = mensaje;
    alerta.hidden = !mensaje;
  }
}

/**
 * Inicializa el botón "Continuar con Google" si el backend lo habilitó.
 * Sin Client ID configurado (o sin internet) el bloque queda oculto y el
 * login con contraseña sigue intacto.
 */
async function inicializarGoogle(raiz, signal) {
  let config = null;
  try {
    config = await api.googleConfig();
  } catch {
    return; // backend inaccesible: sin botón de Google
  }
  if (!config?.habilitado || !config?.client_id) return;
  try {
    await cargarScriptGoogle();
  } catch {
    return; // sin internet: sin botón de Google
  }
  if (signal.aborted || !window.google?.accounts?.id) return;

  window.google.accounts.id.initialize({
    client_id: config.client_id,
    callback: async (respuesta) => {
      mostrarErrorGoogle(raiz, "");
      if (!respuesta?.credential) {
        mostrarErrorGoogle(raiz, "Google no devolvió credencial. Intenta de nuevo.");
        return;
      }
      try {
        const data = await api.loginGoogle(respuesta.credential, !raiz.querySelector("#panel-login").hidden && raiz.querySelector("#recordarme").checked);
        toast(`¡Bienvenido, ${data.usuario.nombre_completo}!`, "exito");
        navegar("/panel");
      } catch (error) {
        mostrarErrorGoogle(raiz, error.message);
      }
    },
    auto_select: false,
  });

  // Medir el espacio disponible al mostrar cada pestaña y al redimensionar.
  raiz.dataset.googleListo = "1";
  alternarPestana(raiz, raiz.querySelector("#tab-registro").getAttribute("aria-selected") === "true");
  const botones = raiz.querySelectorAll(".google-montaje");
  function renderizarBoton(target) {
    const ancho = Math.min(400, Math.floor(target.clientWidth));
    const oscuro = document.documentElement.dataset.theme === "dark";
    const theme = oscuro ? "filled_blue" : "outline";
    const compacto = ancho < 260;
    const estilo = `${theme}:${compacto ? "icono" : ancho}`;
    if (!ancho || target.dataset.estilo === estilo) return;
    target.replaceChildren();
    try {
      window.google.accounts.id.renderButton(target, {
        theme, size: "large",
        ...(compacto ? { type: "icon", shape: "circle" } : {
          type: "standard", shape: "rectangular", width: String(ancho),
        }),
      });
      target.dataset.estilo = estilo;
    } catch {
      mostrarErrorGoogle(raiz, "No se pudo cargar el botón de Google.");
    }
  }
  const observador = new ResizeObserver(entradas => {
    for (const { target } of entradas) renderizarBoton(target);
  });
  botones.forEach(boton => observador.observe(boton));
  window.addEventListener("flux:tema", () => botones.forEach(renderizarBoton), { signal });
  signal.addEventListener("abort", () => observador.disconnect(), { once: true });
  pintarIconos(raiz);
}

export function montarAuth(raiz, esRegistro = false, signal = new AbortController().signal) {
  // El logo ya es un <img> en la plantilla (logo-icon.png transparente);
  // no inyectar SVG aquí para no romperlo.

  const tabLogin = raiz.querySelector("#tab-login");
  const tabRegistro = raiz.querySelector("#tab-registro");
  tabLogin.addEventListener("click", () => alternarPestana(raiz, false));
  tabRegistro.addEventListener("click", () => alternarPestana(raiz, true));
  tabLogin.parentElement.addEventListener("keydown", (evento) => {
    const { key, target } = evento;
    if (target !== tabLogin && target !== tabRegistro) return;
    if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(key)) return;
    evento.preventDefault();
    const registro = key === "End" || (key !== "Home" && target === tabLogin);
    alternarPestana(raiz, registro);
    (registro ? tabRegistro : tabLogin).focus();
  });
  alternarPestana(raiz, esRegistro);
  instalarOjitos(raiz);

  /* ------------------------------ Login ------------------------------ */
  const formLogin = raiz.querySelector("#form-login");
  limpiarErrorEnEntrada(formLogin);
  formLogin.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!validarFormulario(formLogin)) return;
    alertaFormulario(formLogin, "");

    const boton = formLogin.querySelector("button[type=submit]");
    boton.disabled = true;
    try {
      const data = await api.login(
        formLogin.querySelector("#login-usuario").value.trim(),
        formLogin.querySelector("#login-password").value,
        formLogin.querySelector("#recordarme").checked,
      );
      toast(`¡Bienvenido de nuevo, ${data.usuario.nombre_completo}!`, "exito");
      navegar("/panel");
    } catch (error) {
      alertaFormulario(formLogin, error.message);
    } finally {
      boton.disabled = false;
    }
  });

  /* ----------------------------- Registro ---------------------------- */
  const formRegistro = raiz.querySelector("#form-registro");
  limpiarErrorEnEntrada(formRegistro);
  formRegistro.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!validarFormulario(formRegistro)) return;
    alertaFormulario(formRegistro, "");

    const password = formRegistro.querySelector("#reg-password").value;
    const password2 = formRegistro.querySelector("#reg-password2").value;
    if (password !== password2) {
      const err = raiz.querySelector("#err-reg-password2");
      err.textContent = "Las contraseñas no coinciden.";
      err.hidden = false;
      return;
    }

    const boton = formRegistro.querySelector("button[type=submit]");
    boton.disabled = true;
    try {
      await api.registro({
        nombre_completo: formRegistro.querySelector("#reg-nombre").value.trim(),
        username: formRegistro.querySelector("#reg-usuario").value.trim(),
        email: formRegistro.querySelector("#reg-email").value.trim(),
        password,
      });
      toast("Cuenta creada. Inicia sesión con tus credenciales.", "exito");
      navegar("/login");
    } catch (error) {
      alertaFormulario(formRegistro, error.message);
    } finally {
      boton.disabled = false;
    }
  });

  /* ------------------------- Google (si habilitado) ------------------------ */
  inicializarGoogle(raiz, signal);
}
