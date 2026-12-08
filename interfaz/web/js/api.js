// Llamadas al backend de la interfaz (interfaz/servidor.py). Todas van a /api/ en el
// mismo origen; el backend rechaza las que vienen de otras webs.

const JSON_CABECERAS = { "Content-Type": "application/json" };

async function json(respuesta) {
  const cuerpo = await respuesta.json().catch(() => ({}));
  if (!respuesta.ok) throw new Error(cuerpo.error || `Error ${respuesta.status}`);
  return cuerpo;
}

// Lee una respuesta en NDJSON (un evento JSON por línea) según va llegando y llama a
// alEvento con cada uno. Así el chat muestra el progreso del agente sin esperar al final.
async function leerFlujo(respuesta, alEvento) {
  if (!respuesta.ok) await json(respuesta); // lanza el error del backend
  const lector = respuesta.body.getReader();
  const decodificador = new TextDecoder();
  let resto = "";
  for (;;) {
    const { value, done } = await lector.read();
    if (done) break;
    resto += decodificador.decode(value, { stream: true });
    const lineas = resto.split("\n");
    resto = lineas.pop(); // la última puede estar a medias
    for (const linea of lineas) if (linea.trim()) alEvento(JSON.parse(linea));
  }
  if (resto.trim()) alEvento(JSON.parse(resto));
}

// --- Conversación con el agente (respuestas en streaming)
export async function enviarMensaje({ texto, adjuntos, sesion }, alEvento) {
  const r = await fetch("/api/mensaje", {
    method: "POST", headers: JSON_CABECERAS, body: JSON.stringify({ texto, adjuntos, sesion }),
  });
  await leerFlujo(r, alEvento);
}

export async function decidirAprobacion({ sesion, plan_id, motivo, aprobado }, alEvento) {
  const r = await fetch("/api/aprobar", {
    method: "POST", headers: JSON_CABECERAS,
    body: JSON.stringify({ sesion, plan_id, motivo, aprobado }),
  });
  await leerFlujo(r, alEvento);
}

// --- Cuadros de mando (para el menú de la cabecera)
// Devuelve { dashboards: [{ id, nombre, descripcion, url }] }
export const listarCuadros = () => fetch("/api/cuadros").then(json);

// --- Conversaciones guardadas
export const listarConversaciones = () => fetch("/api/conversaciones").then(json);

export const abrirConversacion = (id) =>
  fetch(`/api/conversaciones/${encodeURIComponent(id)}`).then(json);

export const borrarConversacion = (id) =>
  fetch(`/api/conversaciones/${encodeURIComponent(id)}`, { method: "DELETE" }).then(json);

export const guardarConversacion = ({ id, sesion, mensajes }) =>
  fetch("/api/conversaciones", {
    method: "POST", headers: JSON_CABECERAS, body: JSON.stringify({ id, sesion, mensajes }),
  }).then(json);

// --- Ficheros de datos
// Devuelve { limite_mb, carpetas: [{ carpeta, ficheros: [{ ruta, nombre, bytes, admitido }] }] }
export const listarDatos = () => fetch("/api/ficheros").then(json);

// Sube un fichero a datos/subidos/ y devuelve su ruta relativa a datos/.
export const subirFichero = (fichero) =>
  fetch(`/api/ficheros?nombre=${encodeURIComponent(fichero.name)}`, {
    method: "POST", body: fichero,
  }).then(json);
