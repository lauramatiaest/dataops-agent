// Panel derecho: ficheros de datos disponibles en datos/, agrupados por carpeta.
// Pulsar un fichero lo añade (o lo quita) de los ficheros del próximo mensaje. Los que
// superan el tamaño máximo aparecen desactivados.
import { h } from "../../vendor/librerias.min.js";

// Tamaño legible: 1.234 bytes → "1,2 KB".
function tamanoLegible(bytes) {
  const unidades = ["B", "KB", "MB", "GB"];
  let valor = bytes;
  let i = 0;
  while (valor >= 1024 && i < unidades.length - 1) {
    valor /= 1024;
    i += 1;
  }
  return `${valor.toLocaleString("es-ES", { maximumFractionDigits: i ? 1 : 0 })} ${unidades[i]}`;
}

// Una carpeta de datos/, plegable, con sus ficheros.
function Carpeta({ carpeta, ficheros, seleccionados, limiteMb, alAlternar }) {
  return h("details", { className: "carpeta" },
    h("summary", null, carpeta === "." ? "datos" : carpeta, " ",
      h("span", { className: "n" }, ficheros.length)),
    h("ul", null, ficheros.map((f) => h("li", { key: f.ruta },
      h("button", {
        className: seleccionados.includes(f.ruta) ? "fichero elegido" : "fichero",
        disabled: !f.admitido,
        title: f.admitido ? f.ruta : `Supera el máximo de ${limiteMb} MB`,
        onClick: () => alAlternar(f.ruta),
      },
      h("span", { className: "nombre" }, f.nombre),
      h("span", { className: "tamano" }, tamanoLegible(f.bytes)),
      ),
    ))),
  );
}

export default function PanelDatos({ datos, seleccionados, alAlternar, alRecargar, tecnico }) {
  return h("aside", { className: "panel panel-datos" },
    h("div", { className: "cabecera-panel" },
      h("h2", null, tecnico ? "Datos disponibles" : "Tus datos"),
      h("button", {
        className: "icono", title: "Actualizar la lista", "aria-label": "Actualizar la lista",
        onClick: alRecargar,
      }, "↻"),
    ),
    h("p", { className: "ayuda" },
      `Pulsa un fichero para usarlo en tu próximo mensaje. CSV o JSON, máx. ${datos.limite_mb} MB por fichero.`),
    datos.carpetas.length === 0 && h("p", { className: "vacio" }, "No hay ficheros en datos/."),
    datos.carpetas.map(({ carpeta, ficheros }) => h(Carpeta, {
      key: carpeta, carpeta, ficheros, seleccionados, limiteMb: datos.limite_mb, alAlternar,
    })),
  );
}
