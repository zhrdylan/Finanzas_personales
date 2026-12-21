/** La cookie HttpOnly viaja sola. El JWT y el perfil viven en esta pestaña. */
import { API_BASE } from "./config.js";

for (const key of ["flux.tokens", "flux.usuario"]) {
  try { localStorage.removeItem(key); } catch { /* Almacenamiento bloqueado. */ }
}

let usuario = null;
let acceso = null;
let sesion = null;
let renovacion = null;
const canal = typeof BroadcastChannel === "function" ? new BroadcastChannel("flux.sesion") : null;

export const obtenerUsuario = () => usuario;
export const guardarUsuario = (datos) => { if (sesion) usuario = datos; };
export const estaAutenticado = () => Boolean(acceso);
export const obtenerAcceso = () => acceso;
export const obtenerSesion = () => sesion;
export const monedaActual = () => usuario?.moneda || "COP";

export function notificarUsuarioActualizado() {
  window.dispatchEvent(new CustomEvent("flux:usuario-actualizado"));
}

export function exclusivo(accion) {
  return navigator.locks ? navigator.locks.request("flux.cookie", accion) : accion();
}

function avisar() {
  window.dispatchEvent(new Event("flux:plazos"));
}

export function limpiarTokens(motivo = "salida", difundir = true) {
  if (!sesion) return;
  const { id } = sesion;
  sesion = usuario = acceso = null;
  if (difundir) canal?.postMessage({ tipo: "salida", id });
  avisar();
  window.dispatchEvent(new CustomEvent("flux:fin", { detail: motivo }));
}

if (canal) canal.onmessage = ({ data }) => {
  if (!sesion) return;
  if (data.tipo === "inicio" && data.id !== sesion.id) {
    limpiarTokens("cambio", false);
  } else if (data.id === sesion.id) {
    if (data.tipo === "salida") limpiarTokens("salida", false);
    if (data.tipo === "actividad") {
      sesion.inactividad = Math.max(sesion.inactividad, data.hasta);
      avisar();
    }
  }
};

function aplicar(data) {
  const ahora = Date.now();
  sesion = {
    id: data.session_id,
    inactividad: ahora + data.idle_in * 1000,
    limite: ahora + data.absolute_in * 1000,
  };
  if (data.access_token) {
    acceso = data.access_token;
    usuario = data.usuario;
  }
  avisar();
}

export function iniciarSesion(login) {
  return exclusivo(async () => {
    const data = await login();
    aplicar(data);
    canal?.postMessage({ tipo: "inicio", id: sesion.id });
    return data;
  });
}

export class ErrorApi extends Error {
  constructor(status, mensaje) {
    super(mensaje);
    this.status = status;
    this.name = "ErrorApi";
  }
}

function operar(accion) {
  const id = sesion?.id;
  return exclusivo(async () => {
    if (id !== sesion?.id) throw new ErrorApi(401, "La sesión cambió.");
    const headers = { "X-Flux-CSRF": "1" };
    if (id) headers["X-Flux-Session"] = String(id);
    const respuesta = await fetch(`${API_BASE}/auth/${accion}`, {
      method: "POST", headers, cache: "no-store", signal: AbortSignal.timeout(15000),
    });
    if (respuesta.status === 401) {
      if (id === sesion?.id) limpiarTokens("expirada");
      throw new ErrorApi(401, "Tu sesión expiró. Inicia sesión de nuevo.");
    }
    if (!respuesta.ok) throw new ErrorApi(respuesta.status, "No se pudo verificar la sesión.");
    if (accion === "logout") {
      if (id === sesion?.id) limpiarTokens();
      return;
    }
    const data = await respuesta.json();
    if (id !== sesion?.id || (id && data.session_id !== id)) {
      throw new ErrorApi(401, "La sesión cambió.");
    }
    aplicar(data);
    if (accion === "actividad") {
      canal?.postMessage({ tipo: "actividad", id, hasta: sesion.inactividad });
    }
  });
}

export function renovarTokens() {
  renovacion ??= operar("refresh").finally(() => { renovacion = null; });
  return renovacion;
}

export const cerrarSesion = () => operar("logout");
export const registrarActividad = () => operar("actividad");
