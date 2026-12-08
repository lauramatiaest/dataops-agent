// Un mensaje del chat: el de la persona (texto y ficheros elegidos) o la respuesta del
// agente, que se compone de partes: texto, llamadas a herramientas, tarjetas de
// aprobación y errores.
//
// Se muestra distinto según el modo de uso:
// * técnico: todo, incluidas las herramientas (desplegables con parámetros y resultado),
//   el identificador del plan y la duración de la respuesta;
// * negocio: la versión de negocio de la respuesta (con las comprobaciones fallidas en
//   naranja y enlaces con aspecto de botón), una línea con lo que está haciendo el
//   agente mientras trabaja y una tarjeta de aprobación en lenguaje sencillo. Si la
//   versión de negocio no se ha podido preparar, se muestra el texto técnico.
//
// h(etiqueta, propiedades, ...hijos) crea un elemento de la página: por ejemplo,
// h("div", { className: "texto" }, "Hola") equivale a <div class="texto">Hola</div>.
import { h, useEffect, useState } from "../../vendor/librerias.min.js";
import { markdownAmigable, markdownSeguro } from "../markdown.js";

// Qué está haciendo el agente, en palabras sencillas, según la herramienta que usa.
const PASOS_AMIGABLES = [
  [/^(listar_ficheros|perfilar_fichero)$/, "Revisando tus ficheros"],
  [/^(listar_esquema|consultar_solo_lectura|comprobar_relacion|ver_auditoria)$/, "Analizando los datos"],
  [/^(planificar_|descartar_plan|listar_planes)/, "Preparando los cambios"],
  [/^aplicar_plan/, "Guardando los cambios"],
  [/^validar_carga$/, "Comprobando que todo cuadra"],
  [/^(estado_bi|sincronizar_bi|ver_dashboards)$/, "Conectando con los cuadros de mando"],
  [/^(crear|modificar)_pregunta$/, "Creando los gráficos"],
  [/^(crear|modificar)_dashboard$/, "Montando el cuadro de mando"],
];

function pasoAmigable(nombre) {
  const encontrado = PASOS_AMIGABLES.find(([patron]) => patron.test(nombre));
  return encontrado ? encontrado[1] : "Pensando";
}

// Llamada a una herramienta: plegada muestra el nombre y el estado (✓, ✗ o …);
// desplegada, los parámetros y el resultado. Solo en el modo técnico.
function Herramienta({ paso }) {
  const estado = paso.resultado ? (paso.resultado.error ? "error" : "ok") : "curso";
  const icono = { ok: "✓", error: "✗", curso: "…" }[estado];
  return h("details", { className: `herramienta ${estado}` },
    h("summary", null, h("span", { className: "icono" }, icono), " ", paso.nombre),
    h("pre", null, JSON.stringify(paso.entrada, null, 2)),
    paso.resultado && h("pre", { className: "resultado" }, paso.resultado.texto),
  );
}

// Tarjeta para aprobar o denegar un plan destructivo que Claude Code ha bloqueado.
function Aprobacion({ aprobacion, activa, alDecidir, tecnico }) {
  const textos = tecnico
    ? { titulo: "Aprobación necesaria: operación destructiva", si: "Aprobar y aplicar",
      no: "Denegar", motivo: "Motivo del agente: ", aprobado: "Aprobado por ti",
      denegado: "Denegado por ti" }
    : { titulo: "Necesito tu confirmación", si: "Sí, adelante", no: "No, déjalo como está",
      aprobado: "Lo has confirmado", denegado: "Lo has cancelado" };
  const decidida = aprobacion.decision
    ? h("div", { className: "decision" },
      aprobacion.decision === "aprobado" ? textos.aprobado : textos.denegado)
    : h("div", { className: "botones" },
      h("button", { className: "peligro", disabled: !activa, onClick: () => alDecidir(true) },
        textos.si),
      h("button", { disabled: !activa, onClick: () => alDecidir(false) }, textos.no),
    );
  return h("div", { className: `aprobacion ${aprobacion.decision || ""}` },
    h("strong", null, textos.titulo),
    tecnico
      ? h("div", null, "Plan ", h("code", null, aprobacion.plan_id))
      : h("div", null, "Esto borra algo que después no se puede recuperar."),
    // El motivo lo redacta el agente para la auditoría (puede ser técnico): solo en
    // el modo técnico. En el modo negocio, el agente ya lo explica en su mensaje.
    tecnico && aprobacion.motivo &&
      h("div", { className: "motivo" }, `${textos.motivo}${aprobacion.motivo}`),
    decidida,
  );
}

// Ficheros elegidos para un mensaje: la ruta (técnico) o solo el nombre (negocio).
function Etiquetas({ rutas, tecnico }) {
  return h("div", { className: "adjuntos" },
    rutas.map((ruta) => h("span", { key: ruta, className: "chip" },
      tecnico ? ruta : `📄 ${ruta.split("/").pop()}`)));
}

// Una parte de la respuesta del agente.
function Parte({ parte, indice, mensaje, ocupado, alDecidir, tecnico }) {
  switch (parte.tipo) {
    case "texto": {
      const html = tecnico ? markdownSeguro(parte.texto) : markdownAmigable(parte.texto);
      return h("div", { className: "md", dangerouslySetInnerHTML: { __html: html } });
    }
    case "herramienta":
      return tecnico ? h(Herramienta, { paso: parte }) : null;
    case "aprobacion":
      return h(Aprobacion, {
        aprobacion: parte,
        activa: !ocupado,
        tecnico,
        alDecidir: (aprobado) => alDecidir(mensaje, indice, parte, aprobado),
      });
    case "error":
      return h("div", { className: "error" },
        tecnico ? parte.texto : `Algo ha fallado: ${parte.texto}`);
    default:
      return null;
  }
}

// Tiempo transcurrido legible: "8 s", "1 min 05 s".
function duracion(ms) {
  const s = Math.max(0, Math.floor(ms / 1000));
  return s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${String(s % 60).padStart(2, "0")} s`;
}

// Segundos desde que empezó la respuesta; se actualiza cada segundo.
function Cronometro({ inicio }) {
  const [ahora, setAhora] = useState(Date.now());
  useEffect(() => {
    const reloj = setInterval(() => setAhora(Date.now()), 1000);
    return () => clearInterval(reloj);
  }, []);
  return inicio ? h("span", { className: "cronometro" }, ` · ${duracion(ahora - inicio)}`) : null;
}

// Mientras la respuesta está en curso: qué hace el agente (en el modo negocio, el último
// paso en palabras sencillas) y el tiempo transcurrido. No hay porcentaje: el número de
// pasos no se conoce de antemano y un porcentaje inventado engañaría.
function Pensando({ mensaje, tecnico }) {
  const terminado = Boolean(mensaje.fin); // solo falta la versión de negocio
  const ultima = [...mensaje.partes].reverse().find((p) => p.tipo === "herramienta");
  let paso;
  if (tecnico) paso = terminado ? "Preparando la versión de negocio" : "El agente está trabajando";
  else if (terminado) paso = "Preparando la respuesta";
  else paso = ultima ? pasoAmigable(ultima.nombre) : "Pensando";
  return h("div", { className: tecnico ? "pensando" : "pensando amigable" },
    !tecnico && h("span", { className: "puntos" }, h("i"), h("i"), h("i")),
    `${paso}…`, h(Cronometro, { inicio: mensaje.inicio }));
}

// Pie de una respuesta terminada: el tiempo total, a la derecha (en los dos modos) y,
// en el modo técnico, las herramientas que Claude Code denegó. Las conversaciones
// guardadas antes de medir el total usan el tiempo del agente.
function Pie({ mensaje, tecnico }) {
  const fin = mensaje.fin;
  const ms = mensaje.duracion ?? (fin ? fin.segundos * 1000 : undefined);
  const denegadas = tecnico && fin?.denegadas?.length > 0
    ? `Denegado: ${fin.denegadas.join(", ")}` : null;
  if (ms === undefined && !denegadas) return null;
  return h("div", { className: "pie" },
    h("span", null, denegadas),
    ms !== undefined && h("span", { className: "tiempo" }, duracion(ms)));
}

// Partes que se ven en el modo negocio: la versión de negocio en lugar de los textos
// técnicos (si existe) y, siempre, las tarjetas de aprobación y los errores.
function partesNegocio(mensaje) {
  const partes = mensaje.partes.map((parte, indice) => ({ parte, indice }));
  if (mensaje.enCurso) return partes.filter(({ parte }) => parte.tipo === "error");
  if (typeof mensaje.negocio !== "string") return partes; // sin versión: el texto técnico
  return [
    { parte: { tipo: "texto", texto: mensaje.negocio }, indice: -1 },
    ...partes.filter(({ parte }) => parte.tipo === "aprobacion" || parte.tipo === "error"),
  ];
}

export default function Mensaje({ mensaje, ocupado, alDecidir, modo }) {
  const tecnico = modo !== "negocio";
  if (mensaje.rol === "persona") {
    return h("div", { className: "mensaje persona" },
      mensaje.adjuntos?.length > 0 && h(Etiquetas, { rutas: mensaje.adjuntos, tecnico }),
      mensaje.texto && h("div", { className: "texto" }, mensaje.texto),
    );
  }
  const fin = mensaje.fin;
  const visibles = tecnico
    ? mensaje.partes.map((parte, indice) => ({ parte, indice }))
    : partesNegocio(mensaje);
  return h("div", { className: "fila-agente" },
    h("div", { className: "avatar", "aria-hidden": true }, "✦"),
    h("div", { className: "mensaje agente" },
      visibles.map(({ parte, indice }) => h(Parte, {
        key: indice, parte, indice, mensaje, ocupado, alDecidir, tecnico,
      })),
      mensaje.enCurso && h(Pensando, { mensaje, tecnico }),
      !mensaje.enCurso && h(Pie, { mensaje, tecnico }),
    ),
  );
}
