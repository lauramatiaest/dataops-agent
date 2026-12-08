// Componente principal: guarda el estado de la conversación y coordina los tres
// paneles (conversaciones a la izquierda, chat en el centro y datos a la derecha).
// También guarda el modo de uso (técnico o negocio), que elige la persona con el
// interruptor de la cabecera y se recuerda en este navegador. Cada respuesta llega con
// sus dos versiones (la técnica y, al final, la de negocio, evento «negocio») y se
// guardan juntas, así que el interruptor solo elige cuál se muestra.
import { h, useEffect, useRef, useState } from "../vendor/librerias.min.js";
import * as api from "./api.js";
import Entrada from "./componentes/Entrada.js";
import MenuCuadros from "./componentes/MenuCuadros.js";
import Mensaje from "./componentes/Mensaje.js";
import PanelConversaciones from "./componentes/PanelConversaciones.js";
import PanelDatos from "./componentes/PanelDatos.js";

const METABASE = "http://127.0.0.1:3000";
const CLAVE_MODO = "dataops-modo";

// Sugerencias de la pantalla de inicio: pulsar una la escribe en el cuadro de texto.
const SUGERENCIAS = {
  tecnico: [
    "Carga los ficheros elegidos, construye el modelo y crea un dashboard.",
    "Lista los dashboards y enséñame el contenido del último.",
    "Añade al dashboard un gráfico de evolución mensual.",
  ],
  negocio: [
    "Prepara un cuadro de mando con los ficheros que he elegido.",
    "Quiero cambiar un gráfico de uno de mis cuadros de mando.",
    "Borra un cuadro de mando que ya no uso.",
  ],
};

// El modo se recuerda en el navegador; si no se puede leer, se empieza en técnico.
function modoGuardado() {
  try {
    return localStorage.getItem(CLAVE_MODO) === "negocio" ? "negocio" : "tecnico";
  } catch {
    return "tecnico";
  }
}

// Interruptor de dos posiciones para elegir el tipo de usuario.
function InterruptorModo({ modo, alCambiar }) {
  const opcion = (valor, texto) => h("button", {
    className: modo === valor ? "activo" : "",
    "aria-pressed": modo === valor,
    onClick: () => alCambiar(valor),
  }, texto);
  return h("div", { className: "interruptor", role: "group", "aria-label": "Tipo de usuario" },
    opcion("tecnico", "Técnico"),
    opcion("negocio", "Negocio"),
  );
}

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
  // Modo de uso: qué versión de cada respuesta se muestra y cuánto detalle.
  const [modo, setModo] = useState(modoGuardado);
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

  function cambiarModo(nuevo) {
    setModo(nuevo);
    try {
      localStorage.setItem(CLAVE_MODO, nuevo);
    } catch {
      // Sin almacenamiento disponible: el modo dura hasta recargar la página.
    }
  }

  // Desplaza el chat hasta el último mensaje.
  useEffect(() => {
    final.current?.scrollIntoView({ behavior: "smooth" });
  }, [mensajes]);

  // Al terminar cada respuesta (con sus dos versiones), guarda la conversación y
  // refresca el panel izquierdo.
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
        // El agente ha terminado, pero la respuesta sigue en curso hasta que llega su
        // versión de negocio (así el modo negocio nunca enseña el texto técnico).
        for (const a of e.aprobaciones) partes.push({ tipo: "aprobacion", ...a });
        return { ...m, partes, fin: e };
      } else if (e.tipo === "negocio") {
        return e.texto ? { ...m, negocio: e.texto } : { ...m, negocioError: e.error };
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
      { rol: "agente", partes: [], enCurso: true, inicio: Date.now() },
    ]);
    try {
      await peticion(alEvento);
    } catch (err) {
      alEvento({ tipo: "error", texto: String(err.message || err) });
    } finally {
      // Tiempo total de la respuesta (agente y versión de negocio), que queda en el pie.
      actualizarUltimo((m) => ({
        ...m, enCurso: false, duracion: m.inicio ? Date.now() - m.inicio : undefined,
      }));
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

  const tecnico = modo === "tecnico";
  const bloqueado = ocupado;

  // Pantalla de inicio (sin mensajes) o lista de mensajes de la conversación.
  const contenido = mensajes.length === 0
    ? h("div", { className: "bienvenida" },
      h("div", { className: "logo", "aria-hidden": true }, "✦"),
      h("h2", null, tecnico ? "¿Qué hacemos con los datos?" : "¡Hola! ¿Qué quieres analizar hoy?"),
      h("p", null, tecnico
        ? "Pide al agente que cargue ficheros, construya el modelo o cree y modifique dashboards."
        : "Elige tus ficheros a la derecha (o súbelos con el botón +) y cuéntame qué quieres ver."),
      h("div", { className: "sugerencias" }, SUGERENCIAS[modo].map((s) =>
        h("button", { key: s, className: "sugerencia", onClick: () => setTexto(s) }, s))))
    : mensajes.map((m, i) => h(Mensaje, {
      key: i, mensaje: m, ocupado: bloqueado, alDecidir: decidir, modo,
    }));

  // Tres columnas: conversaciones | chat | datos.
  return h("div", { className: `app modo-${modo}` },
    h(PanelConversaciones, {
      conversaciones, activa: idConv, bloqueado,
      alNueva: nueva, alAbrir: abrir, alBorrar: borrar,
    }),
    h("section", { className: "chat" },
      h("header", null,
        h("div", { className: "marca" }, h("h1", null, "DataOps Agent")),
        h("div", { className: "acciones" },
          h(InterruptorModo, { modo, alCambiar: cambiarModo }),
          h(MenuCuadros, { tecnico, urlMetabase: METABASE }),
        ),
      ),
      h("main", null, contenido, h("div", { ref: final })),
      h(Entrada, {
        texto, setTexto, adjuntos, aviso, ocupado: bloqueado,
        alQuitar: alternarFichero, alSubir: subir, alEnviar: enviar, limiteMb: datos.limite_mb,
        tecnico,
      }),
    ),
    h(PanelDatos, {
      datos, seleccionados: adjuntos, alAlternar: alternarFichero, alRecargar: cargarDatos,
      tecnico,
    }),
  );
}
