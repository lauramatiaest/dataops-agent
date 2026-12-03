// Librerías de terceros que usa la interfaz, reunidas en un único módulo.
//
// Este fichero es la ENTRADA: `npm run build` (compilar.mjs) lo empaqueta en
// librerias.min.js, que es el que carga el navegador. Nuestro código (carpeta js/) no
// se compila: el navegador lo ejecuta tal cual, e importa de aquí lo que necesita.
//
// - React: componentes y estado de la interfaz. `h` es React.createElement, la función
//   que crea cada elemento de la página (equivale a escribir una etiqueta HTML).
// - marked: convierte el Markdown de las respuestas del agente en HTML.
// - DOMPurify: limpia ese HTML para que no pueda ejecutar código.
export {
  createElement as h, Fragment, useEffect, useRef, useState,
} from "react";
export { createRoot } from "react-dom/client";
export { marked } from "marked";
export { default as DOMPurify } from "dompurify";
