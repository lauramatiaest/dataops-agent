---
name: reporting
description: Crea, modifica y borra preguntas y dashboards en la herramienta de BI (Metabase) sobre vistas analíticas del proyecto - KPI, secciones, gráficos con formato y plantillas de dashboard (resumen de ventas, clientes, producto). Úsala cuando la persona pida un dashboard, un gráfico, un informe visual, publicar métricas o cambiar o borrar un dashboard existente.
---

# Reporting: preguntas y dashboards

## Antes de empezar

1. `estado_bi`. Si no está disponible o no tiene `base_datos_id`, para y explica cómo
   arrancarlo (`docker compose up -d` y `python scripts/configurar_metabase.py`).
2. Asegúrate de que existen vistas `v_*` para cada métrica (skill `transformacion`; para
   segmentación de clientes, ABC o tendencias, skill `analitica-avanzada`). Las preguntas leen de vistas para
   que un cambio de lógica no obligue a rehacerlas.
3. Si acabas de crear vistas, `sincronizar_bi`.
4. Antes de diseñar, consulta con `consultar_solo_lectura` las columnas y el rango de
   fechas de cada vista: los ajustes citan columnas por su nombre exacto.

## Elegir la visualización

| Qué quieres mostrar | `visualizacion` | Ajustes típicos |
|---|---|---|
| Una cifra (ventas totales, nº de pedidos) | `numero` | `series: [col]`, `formatos` |
| Una cifra y su variación frente al periodo anterior | `tendencia` | SQL con fecha y cifra ordenado por fecha; `eje_x`, `series` |
| Una cifra frente a una meta que da la persona | `progreso` | `objetivo` (obligatorio) |
| Evolución en el tiempo | `lineas` o `area` | `eje_x: mes`, `series`, `titulo_y` |
| Dos magnitudes en el tiempo (importe y pedidos) | `combinado` | `series: ["importe", "pedidos"]`: la primera en barras y las demás en línea, cada una en su eje con su nombre (no pongas `titulo_y`) |
| Comparar categorías | `barras` / `barras_horizontales` (nombres largos o top N) | `mostrar_valores` |
| Composición por categoría y periodo (importe por mes y canal) | `barras` o `area` | `eje_x: mes`, `desglose: canal`, `apilado: true` |
| Reparto de un total (≤ 6 categorías) | `tarta` | `eje_x`, `series` |
| Pasos sucesivos (visitas → pedidos) | `embudo` | |
| Aportación de cada parte a un total | `cascada` | |
| Relación entre dos medidas por elemento | `dispersion` | `eje_x`, `series` |
| Detalle o ranking con varias columnas | `tabla` | `formatos` |

Ajustes (`ajustes` en `crear_pregunta`): `eje_x`, `desglose`, `series`,
`titulo_x`, `titulo_y`, `apilado`, `mostrar_valores`, `formatos`, `objetivo` y `titulos`.
- **Nombres funcionales, nunca técnicos.** Quien mira el dashboard no debe ver
  nombres de columna ni valores con guiones bajos:
  - `titulos`: da en cada pregunta el nombre funcional, con tildes, de **todas** las
    columnas que se ven (eje, series, desglose y, en una `tabla`, todas sus
    columnas): `{"ingreso_eur": "Ingresos (€)", "ocupacion_pct": "Ocupación",
    "adr_eur": "Precio medio por noche"}`. Lo que no indiques sale sin guiones bajos
    pero sin tildes («Ocupacion (%)»).
  - Valores de categoría con guiones bajos o en minúscula (`agencia_online`,
    `doble`): conviértelos en el SQL de la pregunta, sin cambiar la vista:
    `initcap(replace(canal, '_', ' ')) AS canal` → «Agencia Online», «Doble».
  - Títulos de ejes (`titulo_x`, `titulo_y`) y nombres de preguntas, también
    funcionales.
- `formatos`: `{columna: moneda | porcentaje | entero | decimal}`. Usa `moneda` (euros)
  **solo si la moneda está confirmada** en la documentación o por la persona; si no,
  `decimal` y la palabra "Importe" en el título. `porcentaje` añade " %" y espera
  valores 0-100, que es como los calculan las vistas del proyecto.
- `tendencia` compara el último periodo con el anterior: si el último mes está
  incompleto (compruébalo con la fecha máxima), exclúyelo en el SQL y dilo en la
  descripción. Si no, la variación engaña.
- No inventes objetivos para `progreso`: pídeselos a la persona.
- **Rankings largos:** con muchas categorías, Metabase junta las que no caben en una
  barra "Other" que **suma** sus valores (con porcentajes o medias da cifras
  imposibles, p. ej. 526 %). En `barras`/`barras_horizontales` usa como mucho unas 15
  categorías: limita en el SQL a las N peores o mejores (`ORDER BY ... LIMIT 10`) y
  dilo en el título ("Las 10 asignaturas con menor rendimiento"); el detalle completo
  va en una `tabla`.

## Diseñar el dashboard

Un dashboard responde a una pregunta de negocio y se lee de arriba abajo:

1. **Texto de cabecera** (opcional, una o dos frases): qué responde el panel y las
   reglas de negocio que aplican sus vistas (p. ej. "excluye pedidos cancelados").
   **Sin cifras en los textos**: cambian con los datos y el texto no se actualiza.
2. **Fila de KPI**: de 2 a 4 tarjetas `numero`/`tendencia`/`progreso`, tamaño `kpi`.
3. **Secciones** (`{"seccion": "..."}`), cada una con 2-4 gráficos relacionados:
   `medio` para gráficos que van de dos en dos, `tercio` para tres pequeños y `ancho`
   para series temporales largas y tablas.
4. Como mucho unas 10-12 preguntas. Si sale más, propone dos dashboards.

Crea primero todas las preguntas y después el dashboard con `elementos`, en orden de
lectura:

```json
crear_dashboard(nombre="Resumen de ventas", descripcion="...", elementos=[
  {"texto": "Ventas de la tienda online. Las cifras excluyen pedidos cancelados."},
  {"pregunta_id": 101, "tamano": "kpi"}, {"pregunta_id": 102, "tamano": "kpi"},
  {"pregunta_id": 103, "tamano": "kpi"}, {"pregunta_id": 104, "tamano": "kpi"},
  {"seccion": "Evolución"},
  {"pregunta_id": 105, "tamano": "ancho"},
  {"seccion": "Producto"},
  {"pregunta_id": 106, "tamano": "medio"}, {"pregunta_id": 107, "tamano": "medio"}
])
```

Un elemento sin `tamano` va a media anchura. `pregunta_ids=[...]` sirve para algo
rápido: todas las preguntas a media anchura, sin secciones.

## Plantillas

Adáptalas a las vistas que existan; si falta una vista, créala antes (o quita esa
pieza y dilo). Nombres de pregunta en lenguaje de negocio. Son plantillas de ventas:
con datos de otro dominio (notas, consumos, incidencias…) no las fuerces; aplica la
misma estructura (cabecera, fila de KPI, secciones y la guía de elección de gráfico)
con las métricas propias de esos datos.

**Resumen de ventas** (sobre `v_ventas_mensuales`, `v_ventas_por_categoria` y, si
existe, una vista por canal):
- KPI: ventas totales (`numero`), pedidos (`numero`, `entero`), ticket medio
  (`numero`: `sum(importe) / sum(pedidos)`), ventas del último mes completo frente
  al anterior (`tendencia`).
- Sección "Evolución": importe y pedidos por mes (`combinado`, `ancho`).
- Sección "Producto": importe por categoría (`barras_horizontales`, `medio`) y
  reparto por categoría (`tarta`, `medio`).
- Sección "Canal" (si hay vista): importe por mes desglosado por canal (`barras`,
  `desglose: canal`, `apilado: true`, `ancho`). Sin `desglose`, las filas de cada canal
  se pintan como una sola serie y el canal no se ve.

**Clientes** (requiere `v_rfm_clientes`, skill `analitica-avanzada`):
- KPI: clientes con compras (`numero`), clientes "Fieles" (`numero`), clientes "En
  riesgo" (`numero`) y porcentaje de clientes que repiten, con más de un pedido
  (`numero`, `porcentaje`).
- Sección "Segmentos": clientes por segmento (`barras_horizontales`, `medio`) e
  importe por segmento (`tarta`, `medio`).
- Sección "Mejores clientes": top 20 por importe con su segmento (`tabla`, `ancho`).

**Producto** (requiere `v_abc_productos`):
- KPI: productos clase A (`numero`) y su porcentaje del importe (`numero`, `porcentaje`).
- Sección "Pareto": importe por producto en barras y porcentaje acumulado en línea
  (`combinado`, `ancho`; `series: ["importe", "pct_acumulado"]`).
- Sección "Clases ABC": productos e importe por clase (`barras`, `medio`, ×2) y
  detalle de la clase A (`tabla`, `ancho`).

## Entrega

Da el enlace (`url`) y una frase por sección con lo que muestra y la cifra clave,
sacada de `consultar_solo_lectura`, no del gráfico.

## Cambios posteriores

- Cambio de lógica de negocio → modifica la **vista** (skill `transformacion`); el
  dashboard se actualiza solo.
- Cambiar un gráfico (consulta, tipo de gráfico, ajustes o nombre) →
  `modificar_pregunta(pregunta_id, ...)` solo con lo que cambia. Si cambias la
  visualización o los ajustes, pasa todos los ajustes que quieras conservar. Todos los
  dashboards que usan esa pregunta se actualizan solos.
- Cambiar un dashboard existente (nombre, descripción, añadir, quitar o reordenar
  elementos) → no crees uno nuevo:
  1. `ver_dashboards()` para localizarlo (si la persona no da el nombre exacto,
     enséñale la lista y pregunta) y `ver_dashboards(dashboard_id)` para leer sus
     `elementos` actuales.
  2. Explica el cambio y, si no lo ha pedido de forma explícita, pide conformidad.
  3. Crea antes las preguntas nuevas con `crear_pregunta`.
  4. `modificar_dashboard(dashboard_id, elementos=[...])` con la lista **completa** ya
     cambiada: lo que no esté en la lista desaparece del dashboard. La URL no cambia.
- Borrar un dashboard → `planificar_borrado_dashboard(dashboard_id)`, enseña el plan
  (nombre, nº de preguntas; las preguntas se conservan) y aplícalo solo con
  `aplicar_plan_destructivo(plan_id, motivo)` cuando la persona lo apruebe de forma
  expresa. Es definitivo: no pasa por la papelera de Metabase.

## Límites

- Las preguntas pasan el mismo validador que las consultas: un solo SELECT, sin salir
  del esquema del proyecto.
- No hay filtros interactivos de dashboard: si la persona los pide, explícalo y ofrece
  preguntas separadas por la dimensión que quiera (p. ej. una por canal).
- No prometas números que no hayas comprobado con `consultar_solo_lectura`.
