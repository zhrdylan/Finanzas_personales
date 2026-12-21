import { cerrarSesion, limpiarTokens, obtenerSesion, registrarActividad, renovarTokens } from "./sesion.js";
import { toast } from "../utils/ui.js";

const aviso = document.getElementById("aviso-sesion");
const continuar = document.getElementById("continuar-sesion");
const error = document.getElementById("error-sesion");
let reloj;
let proximaActividad = 0;
let enviando = false;

function revisar() {
  clearTimeout(reloj);
  document.getElementById("app").hidden = false;
  const sesion = obtenerSesion();
  if (!sesion) {
    proximaActividad = 0;
    aviso.close();
    error.textContent = "";
    return;
  }
  const absoluto = sesion.limite <= sesion.inactividad;
  const quedan = Math.min(sesion.limite, sesion.inactividad) - Date.now();
  if (quedan <= 0) {
    if (document.hidden && !absoluto) {
      document.getElementById("app").hidden = true;
      return;
    }
    limpiarTokens("expirada", false);
    return;
  }
  if (quedan > 60000) {
    aviso.close();
    error.textContent = "";
    reloj = setTimeout(revisar, quedan - 60000);
    return;
  }
  continuar.hidden = absoluto;
  document.getElementById("motivo-sesion").textContent = absoluto
    ? "Se alcanzará el tiempo máximo. Deberás volver a iniciar sesión."
    : "Por inactividad, tu sesión se cerrará automáticamente.";
  document.getElementById("cuenta-sesion").textContent = Math.ceil(quedan / 1000) + " s";
  if (!aviso.open) aviso.showModal();
  reloj = setTimeout(revisar, Math.min(1000, quedan));
}

async function actividad(explicita) {
  if (!obtenerSesion() || enviando) return;
  if (!explicita && (aviso.open || document.hidden || Date.now() < proximaActividad)) return;
  enviando = true;
  proximaActividad = Date.now() + 15000;
  try {
    await registrarActividad();
  } catch (e) {
    if (e.status !== 401 && explicita) error.textContent = "No se pudo continuar. Revisa tu conexión.";
  } finally {
    enviando = false;
  }
}

export async function salir() {
  try {
    await cerrarSesion();
  } catch (e) {
    if (e.status === 401) return;
    const mensaje = "No se pudo cerrar la sesión. Revisa tu conexión y vuelve a intentarlo.";
    if (aviso.open) error.textContent = mensaje;
    else toast(mensaje, "error");
  }
}

aviso.addEventListener("cancel", (e) => e.preventDefault());
continuar.addEventListener("click", () => actividad(true));
document.getElementById("salir-sesion").addEventListener("click", salir);
window.addEventListener("flux:plazos", revisar);
for (const evento of ["pointerdown", "keydown", "wheel", "touchmove"]) {
  document.addEventListener(evento, (e) => {
    if (e.isTrusted) actividad(false);
  }, { passive: true, capture: true });
}

// Una pestaña suspendida puede haber perdido eventos del resto del navegador.
async function revalidar() {
  const sesion = obtenerSesion();
  if (!sesion) return;
  if (Date.now() >= sesion.limite) return revisar();
  clearTimeout(reloj);
  if (Date.now() >= sesion.inactividad) document.getElementById("app").hidden = true;
  try {
    await renovarTokens();
  } catch (e) {
    revisar();
    if (e.status !== 401) toast("No se pudo verificar la sesión. Revisa tu conexión.", "error");
  }
}
document.addEventListener("visibilitychange", () => { if (!document.hidden) revalidar(); });
window.addEventListener("pageshow", (e) => { if (e.persisted) revalidar(); });
