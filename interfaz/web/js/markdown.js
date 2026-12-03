// Convierte el Markdown de las respuestas del agente en HTML seguro.
// Las respuestas pueden citar texto de los datos (que podría contener HTML malicioso),
// así que el HTML se sanea siempre con DOMPurify, sin imágenes ni formularios, y los
// enlaces se abren en otra pestaña.
import { DOMPurify, marked } from "../vendor/librerias.min.js";

DOMPurify.addHook("afterSanitizeAttributes", (nodo) => {
  if (nodo.tagName === "A") {
    nodo.setAttribute("target", "_blank");
    nodo.setAttribute("rel", "noopener noreferrer");
  }
});

export function markdownSeguro(texto) {
  const html = marked.parse(texto, { async: false, gfm: true });
  return DOMPurify.sanitize(html, { FORBID_TAGS: ["img", "style", "form", "input"] });
}
