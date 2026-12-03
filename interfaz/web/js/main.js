// Punto de entrada de la interfaz web del DataOps Agent: monta el componente App en
// el elemento #raiz de index.html. El navegador ejecuta estos ficheros tal cual (son
// módulos de JavaScript); no hay paso de compilación.
import { createRoot, h } from "../vendor/librerias.min.js";
import App from "./App.js";

createRoot(document.getElementById("raiz")).render(h(App));
