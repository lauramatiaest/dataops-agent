// Botón «Mis cuadros de mando» de la cabecera: despliega la lista de cuadros de mando
// (la pide el backend al servidor MCP con ver_dashboards) y cada uno se abre en otra
// pestaña. Así se va directo a cada cuadro de mando en lugar de a la portada de Metabase.
import { h, useEffect, useState } from "../../vendor/librerias.min.js";
import * as api from "../api.js";

export default function MenuCuadros({ tecnico, urlMetabase }) {
  const [abierto, setAbierto] = useState(false);
  const [estado, setEstado] = useState({ cargando: false, error: "", lista: [] });

  // Se vuelve a pedir la lista cada vez que se abre (puede haber cuadros nuevos).
  useEffect(() => {
    if (!abierto) return;
    setEstado((e) => ({ ...e, cargando: true, error: "" }));
    api.listarCuadros()
      .then((r) => setEstado({ cargando: false, error: "", lista: r.dashboards }))
      .catch((err) => setEstado({ cargando: false, error: String(err.message || err), lista: [] }));
  }, [abierto]);

  let contenido;
  if (estado.cargando) contenido = h("p", { className: "vacio" }, "Cargando…");
  else if (estado.error) {
    contenido = h("p", { className: "error" },
      tecnico ? estado.error : "No se ha podido cargar la lista de cuadros de mando.");
  } else if (estado.lista.length === 0) {
    contenido = h("p", { className: "vacio" }, "Todavía no hay cuadros de mando.");
  } else {
    contenido = h("ul", null, estado.lista.map((c) => h("li", { key: c.id },
      h("a", { href: c.url, target: "_blank", rel: "noopener noreferrer",
        onClick: () => setAbierto(false) }, c.nombre || `Cuadro de mando ${c.id}`))));
  }

  return h("div", { className: "menu-cuadros" },
    h("button", {
      className: "enlace-boton", "aria-expanded": abierto,
      onClick: () => setAbierto((a) => !a),
    }, tecnico ? "Dashboards ▾" : "Mis cuadros de mando ▾"),
    abierto && h("div", { className: "fondo-menu", onClick: () => setAbierto(false) }),
    abierto && h("div", { className: "desplegable" },
      contenido,
      tecnico && h("a", {
        className: "pie-menu", href: urlMetabase, target: "_blank", rel: "noopener noreferrer",
      }, "Abrir Metabase"),
    ),
  );
}
