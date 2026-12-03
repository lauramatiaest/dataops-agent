// Panel izquierdo: conversaciones guardadas. Pulsar una la abre (y se puede continuar);
// el botón × la elimina tras confirmarlo.
import { h } from "../../vendor/librerias.min.js";

function Conversacion({ conversacion, activa, bloqueado, alAbrir, alBorrar }) {
  return h("li", { className: activa ? "activa" : "" },
    h("button", {
      className: "abrir", title: conversacion.titulo, disabled: bloqueado,
      onClick: () => alAbrir(conversacion.id),
    },
    h("span", { className: "titulo" }, conversacion.titulo),
    h("span", { className: "fecha" }, conversacion.actualizada),
    ),
    h("button", {
      className: "borrar", title: "Eliminar conversación", "aria-label": "Eliminar conversación",
      disabled: bloqueado, onClick: () => alBorrar(conversacion),
    }, "×"),
  );
}

export default function PanelConversaciones({
  conversaciones, activa, bloqueado, alNueva, alAbrir, alBorrar,
}) {
  return h("aside", { className: "panel panel-conversaciones" },
    h("button", { className: "principal ancho", onClick: alNueva, disabled: bloqueado },
      "Nueva conversación"),
    h("h2", null, "Conversaciones"),
    conversaciones.length === 0 &&
      h("p", { className: "vacio" }, "Aún no hay conversaciones guardadas."),
    h("ul", null, conversaciones.map((c) => h(Conversacion, {
      key: c.id, conversacion: c, activa: c.id === activa, bloqueado, alAbrir, alBorrar,
    }))),
  );
}
