# Interfaz web (frontend)

Chat en React para hablar con el DataOps Agent sin terminal. El backend que la sirve y
habla con Claude Code está en `../servidor.py`.

**No hay paso de compilación para el código de la interfaz:** los ficheros de `js/` son
módulos de JavaScript que el navegador ejecuta tal cual. Lo único empaquetado son las
librerías de terceros, en `vendor/librerias.min.js`.

## Estructura

| Fichero | Qué hace |
|---|---|
| `index.html` | Página que carga `estilos.css` y el módulo `js/main.js`. |
| `estilos.css` | Estilos: tres columnas (conversaciones, chat y datos) y colores de cada modo (técnico en azul, negocio en violeta). |
| `js/main.js` | Punto de entrada: monta `App` en la página. |
| `js/App.js` | Estado de la conversación, interruptor de modo (técnico / negocio), recepción de la versión de negocio de cada respuesta y coordinación de los paneles. |
| `js/api.js` | Llamadas al backend (`/api/...`), incluida la lectura en streaming de las respuestas. |
| `js/markdown.js` | Convierte las respuestas del agente en HTML seguro (marked + DOMPurify); en el modo negocio, además, marca [!] en naranja y da texto a los enlaces. |
| `js/componentes/Mensaje.js` | Un mensaje del chat: versión técnica (texto y herramientas) o de negocio, y tarjeta de aprobación. |
| `js/componentes/MenuCuadros.js` | Botón «Mis cuadros de mando» de la cabecera: lista de cuadros de mando con su enlace. |
| `js/componentes/Entrada.js` | Ficheros elegidos, botón + para subir, cuadro de texto y Enviar. |
| `js/componentes/PanelConversaciones.js` | Panel izquierdo: conversaciones guardadas (abrir y eliminar). |
| `js/componentes/PanelDatos.js` | Panel derecho: ficheros de `datos/` que se pueden usar. |
| `vendor/entrada.js` | Lista de las librerías de terceros que se usan (React, marked, DOMPurify). |
| `vendor/librerias.min.js` | **Librerías de terceros empaquetadas y minificadas** (no es código del proyecto). |
| `compilar.mjs`, `package.json` | Empaquetado de las librerías con esbuild. |

Los componentes usan `h(etiqueta, propiedades, ...hijos)` (es `React.createElement`)
para crear los elementos de la página: `h("div", { className: "texto" }, "Hola")`
equivale a `<div class="texto">Hola</div>`. Así el navegador puede ejecutar el código
sin traducir JSX.

## Actualizar las librerías

Solo hace falta si se cambia la versión de React, marked o DOMPurify en `package.json`:

```bash
cd interfaz/web
npm install
npm run build
```
