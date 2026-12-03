// Un mensaje del chat: el de la persona (texto y ficheros elegidos) o la respuesta del
// agente, que se compone de partes: texto, llamadas a herramientas, tarjetas de
// aprobación y errores.
//
// h(etiqueta, propiedades, ...hijos) crea un elemento de la página: por ejemplo,
// h("div", { className: "texto" }, "Hola") equivale a <div class="texto">Hola</div>.
import { h } from "../../vendor/librerias.min.js";
import { markdownSeguro } from "../markdown.js";

// Llamada a una herramienta: plegada muestra el nombre y el estado (✓, ✗ o …);
// desplegada, los parámetros y el resultado.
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
function Aprobacion({ aprobacion, activa, alDecidir }) {
  const decidida = aprobacion.decision
    ? h("div", { className: "decision" },
      aprobacion.decision === "aprobado" ? "Aprobado por ti" : "Denegado por ti")
    : h("div", { className: "botones" },
      h("button", { className: "peligro", disabled: !activa, onClick: () => alDecidir(true) },
        "Aprobar y aplicar"),
      h("button", { disabled: !activa, onClick: () => alDecidir(false) }, "Denegar"),
    );
  return h("div", { className: `aprobacion ${aprobacion.decision || ""}` },
    h("strong", null, "Aprobación necesaria: operación destructiva"),
    h("div", null, "Plan ", h("code", null, aprobacion.plan_id)),
    aprobacion.motivo && h("div", { className: "motivo" }, `Motivo del agente: ${aprobacion.motivo}`),
    decidida,
  );
}

// Ficheros elegidos para un mensaje: se muestra solo la ruta, sin iconos.
function Etiquetas({ rutas }) {
  return h("div", { className: "adjuntos" },
    rutas.map((ruta) => h("span", { key: ruta, className: "chip" }, ruta)));
}

// Una parte de la respuesta del agente.
function Parte({ parte, indice, mensaje, ocupado, alDecidir }) {
  switch (parte.tipo) {
    case "texto":
      return h("div", { className: "md", dangerouslySetInnerHTML: { __html: markdownSeguro(parte.texto) } });
    case "herramienta":
      return h(Herramienta, { paso: parte });
    case "aprobacion":
      return h(Aprobacion, {
        aprobacion: parte,
        activa: !ocupado,
        alDecidir: (aprobado) => alDecidir(mensaje, indice, parte, aprobado),
      });
    case "error":
      return h("div", { className: "error" }, parte.texto);
    default:
      return null;
  }
}

export default function Mensaje({ mensaje, ocupado, alDecidir }) {
  if (mensaje.rol === "persona") {
    return h("div", { className: "mensaje persona" },
      mensaje.adjuntos?.length > 0 && h(Etiquetas, { rutas: mensaje.adjuntos }),
      h("div", { className: "texto" }, mensaje.texto),
    );
  }
  const fin = mensaje.fin;
  return h("div", { className: "mensaje agente" },
    mensaje.partes.map((parte, i) =>
      h(Parte, { key: i, parte, indice: i, mensaje, ocupado, alDecidir })),
    mensaje.enCurso && h("div", { className: "pensando" }, "El agente está trabajando…"),
    fin && h("div", { className: "pie" },
      `${fin.segundos} s`,
      fin.denegadas?.length > 0 && ` · denegado: ${fin.denegadas.join(", ")}`),
  );
}
