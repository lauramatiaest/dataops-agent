// Empaqueta las librerías de terceros (vendor/entrada.js) en vendor/librerias.min.js.
//
// Solo se empaquetan las librerías: el código de la interfaz (js/) no se compila y el
// navegador lo ejecuta tal cual. Hace falta volver a ejecutarlo solo al cambiar de
// versión de React, marked o DOMPurify (package.json).
import { build } from "esbuild";

const CABECERA = `/*
 * LIBRERÍAS DE TERCEROS (React, React DOM, marked y DOMPurify), empaquetadas y
 * minificadas como se distribuyen. No es código del proyecto y no se edita a mano.
 * Se genera desde vendor/entrada.js con: cd interfaz/web && npm install && npm run build
 * El código de la interfaz está en interfaz/web/js/.
 */`;

await build({
  entryPoints: ["vendor/entrada.js"],
  bundle: true,
  format: "esm",
  minify: true,
  target: "es2020",
  legalComments: "none",
  banner: { js: CABECERA },
  define: { "process.env.NODE_ENV": '"production"' },
  outfile: "vendor/librerias.min.js",
});
