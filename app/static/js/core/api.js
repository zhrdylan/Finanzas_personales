/** Cliente HTTP. Reintenta una vez sin confundir desconexión con expiración. */
import { API_BASE } from "./config.js";
import { ErrorApi, estaAutenticado, exclusivo, limpiarTokens, obtenerAcceso, obtenerSesion, renovarTokens } from "./sesion.js";

export { ErrorApi };

async function autenticarRespuesta(respuesta, acceso, id, reintento) {
  if (!id || id !== obtenerSesion()?.id) throw new ErrorApi(401, "La sesión cambió.");
  if (respuesta.status !== 401) return false;
  if (!reintento) {
    limpiarTokens("expirada");
    throw new ErrorApi(401, "Tu sesión expiró.");
  }
  if (acceso === obtenerAcceso()) await renovarTokens();
  return true;
}

function mensajeDeError(data, status) {
  let detalle = data?.detail ?? data?.error;
  if (Array.isArray(detalle)) {
    detalle = detalle.map((d) => {
      const campo = Array.isArray(d.loc) ? d.loc[d.loc.length - 1] : "dato";
      return `${campo}: ${d.msg}`;
    }).join(" · ");
  }
  if (!detalle && Array.isArray(data?.errores)) detalle = data.errores.join(" · ");
  if (!detalle) detalle = `Error del servidor (${status})`;
  return typeof detalle === "string" ? detalle : "Error en la solicitud";
}

/**
 * Realiza una petición a la API.
 * @param {string} ruta     Ruta relativa (p. ej. "/movimientos").
 * @param {object} opciones { metodo, cuerpo, autenticado, reintento, params }
 */
async function peticion(ruta, {
  metodo = "GET", cuerpo, autenticado = true, reintento = true, params, signal,
} = {}) {
  let url = `${API_BASE}${ruta}`;
  if (params) {
    const qs = new URLSearchParams();
    for (const [clave, valor] of Object.entries(params)) {
      if (valor !== "" && valor !== null && valor !== undefined) qs.append(clave, valor);
    }
    const texto = qs.toString();
    if (texto) url += `?${texto}`;
  }

  const cabeceras = {};
  if (ruta.startsWith("/auth/") && metodo === "POST") cabeceras["X-Flux-CSRF"] = "1";
  let cuerpoFinal;
  if (cuerpo instanceof URLSearchParams) {
    cuerpoFinal = cuerpo; // fetch asigna el Content-Type del formulario
  } else if (cuerpo !== undefined) {
    cabeceras["Content-Type"] = "application/json";
    cuerpoFinal = JSON.stringify(cuerpo);
  }
  const acceso = obtenerAcceso();
  const id = obtenerSesion()?.id;
  if (autenticado && acceso) {
    cabeceras["Authorization"] = `Bearer ${acceso}`;
  }

  // Solo se bloquea fetch. Un 401 debe liberar el bloqueo antes de renovar.
  const enviar = () => {
    if (autenticado && (!id || id !== obtenerSesion()?.id)) {
      throw new ErrorApi(401, "La sesión cambió.");
    }
    return fetch(url, { method: metodo, headers: cabeceras, body: cuerpoFinal, signal });
  };
  const borraCookie = ruta === "/auth/logout-todos" || ruta === "/usuarios/me/password";
  const respuesta = await (borraCookie ? exclusivo(enviar) : enviar());

  if (autenticado && await autenticarRespuesta(respuesta, acceso, id, reintento)) {
    return peticion(ruta, { metodo, cuerpo, autenticado, reintento: false, params, signal });
  }

  if (!respuesta.ok) {
    let data = null;
    try { data = await respuesta.json(); } catch { /* respuesta sin JSON */ }
    throw new ErrorApi(respuesta.status, mensajeDeError(data, respuesta.status));
  }

  if (respuesta.status === 204) return null;
  return respuesta.json();
}

/**
 * Descarga un archivo binario (CSV/PDF) disparando la descarga del navegador.
 * Reutiliza la autenticación y la renovación de sesión de peticion().
 * @param {string} ruta     Ruta relativa (p. ej. "/exports/transactions.csv").
 * @param {object} opciones { params, reintento }
 * @returns {Promise<string>} nombre del archivo descargado.
 */
export async function descargarArchivo(ruta, { params, reintento = true } = {}) {
  let url = `${API_BASE}${ruta}`;
  if (params) {
    const qs = new URLSearchParams();
    for (const [clave, valor] of Object.entries(params)) {
      if (valor !== "" && valor !== null && valor !== undefined) qs.append(clave, valor);
    }
    const texto = qs.toString();
    if (texto) url += `?${texto}`;
  }

  const acceso = obtenerAcceso();
  const id = obtenerSesion()?.id;
  const cabeceras = {};
  if (acceso) cabeceras["Authorization"] = `Bearer ${acceso}`;

  const respuesta = await fetch(url, { headers: cabeceras });

  if (await autenticarRespuesta(respuesta, acceso, id, reintento)) {
    return descargarArchivo(ruta, { params, reintento: false });
  }

  if (!respuesta.ok) {
    let data = null;
    try { data = await respuesta.json(); } catch { /* respuesta sin JSON */ }
    throw new ErrorApi(respuesta.status, mensajeDeError(data, respuesta.status));
  }

  const dispuesto = respuesta.headers.get("Content-Disposition") || "";
  const coincidencia = dispuesto.match(/filename="([^"]+)"/);
  const nombre = (coincidencia && coincidencia[1]) || "flux_exportacion";

  const blob = await respuesta.blob();
  const enlace = document.createElement("a");
  const objetoUrl = URL.createObjectURL(blob);
  enlace.href = objetoUrl;
  enlace.download = nombre;
  document.body.append(enlace);
  enlace.click();
  enlace.remove();
  setTimeout(() => URL.revokeObjectURL(objetoUrl), 4000);
  return nombre;
}

export { estaAutenticado };
export default peticion;
