// Componente principal: guarda el estado de la conversación y coordina los tres
// paneles (conversaciones a la izquierda, chat en el centro y datos a la derecha).
import { h, useEffect, useRef, useState } from "../vendor/librerias.min.js";
import * as api from "./api.js";
import Entrada from "./componentes/Entrada.js";
import Mensaje from "./componentes/Mensaje.js";
import PanelConversaciones from "./componentes/PanelConversaciones.js";
import PanelDatos from "./componentes/PanelDatos.js";

const METABASE = "http://127.0.0.1:3000";

export default function App() {
  // Conversación actual
  const [mensajes, setMensajes] = useState([]);
  const [sesion, setSesion] = useState(null); // última sesión de Claude Code (para --resume)
  const [idConv, setIdConv] = useState(null); // primera sesión: identifica la conversación
  const [ocupado, setOcupado] = useState(false);
  // Lo que se está escribiendo
  const [texto, setTexto] = useState("");
  const [adjuntos, setAdjuntos] = useState([]); // rutas relativas a datos/
  const [aviso, setAviso] = useState("");
  // Paneles laterales
  const [conversaciones, setConversaciones] = useState([]);
  const [datos, setDatos] = useState({ limite_mb: 200, carpetas: [] });
  const final = useRef(null);

  const cargarConversaciones = () => api.listarConversaciones().then(setConversaciones).catch(() => {});
  const cargarDatos = () => api.listarDatos().then(setDatos).catch(() => {});

  useEffect(() => {
    cargarConversaciones();
    cargarDatos();
  }, []);

  // Desplaza el chat hasta el último mensaje.
  useEffect(() => {
    final.current?.scrollIntoView({ behavior: "smooth" });
  }, [mensajes]);

  // Al terminar cada respuesta, guarda la conversación y refresca el panel izquierdo.
  useEffect(() => {
    if (ocupado || !idConv || !sesion || mensajes.length === 0) return;
    api.guardarConversacion({ id: idConv, sesion, mensajes })
      .then(cargarConversaciones)
      .catch(() => {});
  }, [ocupado]);

  // Sustituye el último mensaje (la respuesta en curso del agente).
  const actualizarUltimo = (cambio) =>
    setMensajes((ms) => [...ms.slice(0, -1), cambio(ms[ms.length - 1])]);

  // Incorpora un evento del backend a la respuesta en curso.
  function alEvento(e) {
    if ((e.tipo === "sesion" || e.tipo === "fin") && e.sesion) {
      setSesion(e.sesion);
      setIdConv((id) => id || e.sesion);
    }
    actualizarUltimo((m) => {
      const partes = [...m.partes];
      if (e.tipo === "texto") partes.push({ tipo: "texto", texto: e.texto });
      else if (e.tipo === "herramienta") partes.push({ ...e });
      else if (e.tipo === "resultado") {
        const i = partes.findIndex((p) => p.tipo === "herramienta" && p.id === e.id);
        if (i >= 0) partes[i] = { ...partes[i], resultado: e };
      } else if (e.tipo === "error") partes.push({ tipo: "error", texto: e.texto });
      else if (e.tipo === "fin") {
        for (const a of e.aprobaciones) partes.push({ tipo: "aprobacion", ...a });
        return { ...m, partes, enCurso: false, fin: e };
      }
      return { ...m, partes };
    });
  }

  // Añade la respuesta vacía del agente y la va rellenando con los eventos.
  async function conversar(peticion, mensajePersona) {
    setOcupado(true);
    setMensajes((ms) => [
      ...ms,
      ...(mensajePersona ? [mensajePersona] : []),
      { rol: "agente", partes: [], enCurso: true },
    ]);
    try {
      await peticion(alEvento);
    } catch (err) {
      alEvento({ tipo: "error", texto: String(err.message || err) });
    } finally {
      actualizarUltimo((m) => ({ ...m, enCurso: false }));
      setOcupado(false);
    }
  }

  function enviar() {
    const t = texto.trim();
    if ((!t && adjuntos.length === 0) || ocupado) return;
    const peticion = { texto: t, adjuntos, sesion };
    conversar((alEv) => api.enviarMensaje(peticion, alEv), { rol: "persona", texto: t, adjuntos });
    setTexto("");
    setAdjuntos([]);
    setAviso("");
  }

  function decidir(mensaje, indice, parte, aprobado) {
    // Marca la tarjeta como decidida para que no se pueda pulsar dos veces.
    setMensajes((ms) => ms.map((m) => (m !== mensaje ? m : {
      ...m,
      partes: m.partes.map((p, i) => (i === indice ? { ...p, decision: aprobado ? "aprobado" : "denegado" } : p)),
    })));
    const peticion = { sesion, plan_id: parte.plan_id, motivo: parte.motivo, aprobado };
    conversar((alEv) => api.decidirAprobacion(peticion, alEv));
  }

  // Sube ficheros desde el equipo; los que superan el límite ni se envían.
  async function subir(ficheros) {
    setAviso("");
    const limite = datos.limite_mb * 1024 * 1024;
    for (const f of ficheros) {
      if (f.size > limite) {
        setAviso(`${f.name} ocupa más de ${datos.limite_mb} MB, el máximo por fichero.`);
        continue;
      }
      try {
        const { ruta } = await api.subirFichero(f);
        setAdjuntos((as) => (as.includes(ruta) ? as : [...as, ruta]));
      } catch (err) {
        setAviso(`${f.name}: ${err.message}`);
      }
    }
    cargarDatos();
  }

  const alternarFichero = (ruta) =>
    setAdjuntos((as) => (as.includes(ruta) ? as.filter((x) => x !== ruta) : [...as, ruta]));

  function nueva() {
    setMensajes([]);
    setSesion(null);
    setIdConv(null);
    setAdjuntos([]);
    setAviso("");
  }

  async function abrir(id) {
    try {
      const c = await api.abrirConversacion(id);
      setMensajes(c.mensajes);
      setSesion(c.sesion);
      setIdConv(c.id);
      setAdjuntos([]);
      setAviso("");
    } catch {
      setAviso("No se ha podido abrir la conversación.");
    }
  }

  async function borrar(conversacion) {
    if (!window.confirm(`¿Eliminar la conversación «${conversacion.titulo}»?`)) return;
    await api.borrarConversacion(conversacion.id).catch(() => {});
    if (conversacion.id === idConv) nueva();
    cargarConversaciones();
  }

  // Pantalla de inicio (sin mensajes) o lista de mensajes de la conversación.
  const contenido = mensajes.length === 0
    ? h("div", { className: "bienvenida" },
      h("p", null, "Pide al agente que cargue ficheros, construya el modelo o cree un dashboard."),
      h("p", null, "Elige ficheros en el panel de la derecha o súbelos desde tu equipo con el botón +."))
    : mensajes.map((m, i) => h(Mensaje, { key: i, mensaje: m, ocupado, alDecidir: decidir }));

  // Tres columnas: conversaciones | chat | datos.
  return h("div", { className: "app" },
    h(PanelConversaciones, {
      conversaciones, activa: idConv, bloqueado: ocupado,
      alNueva: nueva, alAbrir: abrir, alBorrar: borrar,
    }),
    h("section", { className: "chat" },
      h("header", null,
        h("h1", null, "DataOps Agent"),
        h("a", { href: METABASE, target: "_blank", rel: "noopener noreferrer" }, "Abrir Metabase"),
      ),
      h("main", null, contenido, h("div", { ref: final })),
      h(Entrada, {
        texto, setTexto, adjuntos, aviso, ocupado,
        alQuitar: alternarFichero, alSubir: subir, alEnviar: enviar, limiteMb: datos.limite_mb,
      }),
    ),
    h(PanelDatos, {
      datos, seleccionados: adjuntos, alAlternar: alternarFichero, alRecargar: cargarDatos,
    }),
  );
}
