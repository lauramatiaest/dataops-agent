// Zona de escritura: ficheros elegidos, botón + para subir ficheros desde el equipo,
// cuadro de texto y botón Enviar. Intro envía; Mayús+Intro hace un salto de línea.
import { h, useRef } from "../../vendor/librerias.min.js";

export default function Entrada({
  texto, setTexto, adjuntos, alQuitar, alSubir, alEnviar, ocupado, limiteMb, aviso, tecnico,
}) {
  // Selector de ficheros del sistema, oculto: lo abre el botón +.
  const selector = useRef(null);

  const etiquetas = adjuntos.length > 0 && h("div", { className: "adjuntos" },
    adjuntos.map((ruta) => h("span", { key: ruta, className: "chip" },
      tecnico ? ruta : `📄 ${ruta.split("/").pop()}`,
      h("button", { title: "Quitar", "aria-label": `Quitar ${ruta}`, onClick: () => alQuitar(ruta) }, "×"),
    )));

  const alPulsarTecla = (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      alEnviar();
    }
  };

  return h("footer", null,
    aviso && h("div", { className: "error" }, aviso),
    etiquetas,
    h("div", { className: "entrada" },
      h("button", {
        className: "adjuntar",
        title: `Subir ficheros CSV o JSON (máx. ${limiteMb} MB)`,
        "aria-label": "Subir ficheros",
        disabled: ocupado,
        onClick: () => selector.current.click(),
      }, "+"),
      h("input", {
        ref: selector, type: "file", accept: ".csv,.json", multiple: true, hidden: true,
        onChange: (e) => { alSubir([...e.target.files]); e.target.value = ""; },
      }),
      h("textarea", {
        value: texto,
        placeholder: tecnico
          ? "Escribe tu petición… (Intro para enviar, Mayús+Intro para salto de línea)"
          : "Escribe lo que necesitas…",
        onChange: (e) => setTexto(e.target.value),
        onKeyDown: alPulsarTecla,
      }),
      h("button", { className: "principal", onClick: alEnviar, disabled: ocupado }, "Enviar"),
    ),
    h("div", { className: "limite" }, `Ficheros CSV o JSON, máx. ${limiteMb} MB por fichero.`),
  );
}
