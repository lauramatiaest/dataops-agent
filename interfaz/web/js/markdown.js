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

// Texto de un enlace según a qué apunta, para no enseñar direcciones web.
function textoEnlace(href) {
  if (href.includes("/dashboard/")) return "Abrir el cuadro de mando";
  if (href.includes("/question/")) return "Ver el gráfico";
  return "Abrir enlace";
}

// Versión para el modo negocio. Sobre el HTML ya saneado:
// * cada marca [!] que escribe el agente (comprobación que no ha ido bien) se cambia
//   por una exclamación naranja;
// * un enlace cuyo texto es la propia dirección (http://...) pasa a tener un texto
//   descriptivo y aspecto de botón.
// Se trabaja sobre los nodos del documento, sin insertar HTML nuevo.
export function markdownAmigable(texto) {
  const plantilla = document.createElement("template");
  plantilla.innerHTML = markdownSeguro(texto);

  for (const enlace of plantilla.content.querySelectorAll("a[href]")) {
    const href = enlace.getAttribute("href");
    if (/^https?:\/\//.test(enlace.textContent.trim())) enlace.textContent = textoEnlace(href);
    enlace.classList.add("enlace-boton");
  }

  // Recorre los nodos de texto (fuera de bloques de código) buscando "[!]".
  const recorrido = document.createTreeWalker(plantilla.content, NodeFilter.SHOW_TEXT);
  const conMarca = [];
  while (recorrido.nextNode()) {
    const nodo = recorrido.currentNode;
    if (nodo.nodeValue.includes("[!]") && !nodo.parentElement?.closest("code, pre")) {
      conMarca.push(nodo);
    }
  }
  for (const nodo of conMarca) {
    const trozos = nodo.nodeValue.split("[!]");
    const fragmento = document.createDocumentFragment();
    trozos.forEach((trozo, i) => {
      if (i > 0) {
        const marca = document.createElement("span");
        marca.className = "alerta";
        marca.title = "Algo no ha ido bien";
        marca.textContent = "!";
        fragmento.append(marca);
      }
      if (trozo) fragmento.append(document.createTextNode(trozo));
    });
    nodo.replaceWith(fragmento);
  }
  // Marca la línea (párrafo o viñeta) que contiene la exclamación para resaltarla.
  for (const marca of plantilla.content.querySelectorAll(".alerta")) {
    marca.closest("li, p")?.classList.add("con-alerta");
  }
  return plantilla.innerHTML;
}
