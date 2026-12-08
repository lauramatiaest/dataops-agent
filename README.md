# DataOps Agent

**Agente de IA extensible mediante skills y MCP que, desde Claude Code, construye
modelos de datos analíticos en PostgreSQL y dashboards en Metabase a partir de ficheros
CSV/JSON, con barreras de seguridad y auditoría.**

Prototipo del Trabajo de Fin de Grado (Ingeniería Informática, Universidad Europea,
2026-27). Objetivo TRL 4: prototipo de extremo a extremo en laboratorio, con datos
sintéticos.

## Qué es

Un analista de BI le pide a Claude Code, en lenguaje natural, cosas como *"carga estos
ficheros, relaciónalos y hazme un dashboard de ventas mensuales sin cancelados"*. El
agente lo hace, pero **no con acceso libre a la base de datos**, sino a través de un
servidor MCP propio que solo ofrece operaciones seguras:

- **Lee y perfila** ficheros (tipos, nulos, cardinalidad, candidatas a clave).
- **Planifica antes de escribir:** cada cambio es un *plan* con el SQL exacto, su
  impacto y sus bloqueos, que la persona ve antes de aplicarlo.
- **No inventa relaciones:** comprueba huérfanos antes de crear una clave foránea y
  pregunta si los nombres no aportan evidencia.
- **Pide aprobación humana** para todo lo destructivo (DROP, TRUNCATE, DELETE).
- **Valida de forma determinista** cada carga (recuentos, sumas de control, unicidad).
- **Audita** cada llamada (quién, qué, cuándo, resultado, plan) en una tabla de solo
  anexado y en JSONL.
- **Analiza en profundidad:** segmentación de clientes por recencia y frecuencia,
  ABC/Pareto de productos y variación interanual, como vistas con SQL probado.
- **Publica** dashboards completos en Metabase (fila de KPI, secciones, 13 tipos de
  gráfico con formato).
- **Trabaja por fases** en un proyecto completo (configuración, descubrimiento, diseño,
  construcción y validación) y no construye nada hasta que la persona aprueba el
  diseño.

El comportamiento del agente (cuándo perfilar, cuándo preguntar, cómo validar) vive en
`CLAUDE.md` y en **skills** (`.claude/skills/*/SKILL.md`), de modo que se puede ampliar
con nuevas capacidades sin tocar el núcleo; la skill `diagnostico-reparacion` es el
ejemplo: detecta duplicados, columnas renombradas y cambios de unidad en una entrega y
la repara **al cargarla**, sin modificar el fichero, con un plan revisable y auditado
(`planificar_carga_transformada`).

Coste: **solo la suscripción de Claude.** El producto no llama a la API de Claude ni a
ningún servicio de pago; todo lo demás es open source y local.

## Arquitectura

```mermaid
flowchart LR
    U([Analista]) -->|lenguaje natural| CC

    subgraph CC [Claude Code · suscripción]
        direction TB
        M[CLAUDE.md<br/>reglas del agente]
        S[Skills<br/>proyecto-completo · fases<br/>ingesta · modelado · transformación<br/>analítica avanzada · reporting<br/>validación · diagnóstico]
        P[Permisos .claude/settings.json<br/>ask: aplicar_plan_destructivo]
    end

    CC <-->|MCP Streamable HTTP<br/>127.0.0.1:8080 · token| MCP

    subgraph MCP [Servidor MCP dataops · Python 3.12 · contenedor mcp]
        direction TB
        H[Herramientas<br/>lectura · planificar_* · aplicar_plan · BI]
        V[Validador SQL<br/>sqlglot]
        PL[Planes<br/>planificar → aplicar]
        VA[Validaciones<br/>deterministas]
        AU[Auditoría<br/>JSONL + tabla]
        BI[MetabaseAdapter]
        H --> V & PL & VA & AU
        H --> BI
    end

    subgraph DC [Docker Compose · local]
        PG[(PostgreSQL 16<br/>esquema por proyecto<br/>rol lector / rol escritor)]
        MB[Metabase OSS<br/>v0.64.2.8]
    end

    F["Ficheros CSV · JSON<br/>(carpeta datos)"] --> H
    PL -->|rol escritor<br/>una transacción| PG
    H -->|rol lector<br/>solo lectura| PG
    BI -->|API REST| MB
    MB -->|rol lector| PG
```

### Barreras de seguridad (defensa en profundidad)

| Capa | Qué impide | Dónde |
|---|---|---|
| Reglas del agente | Escribir sin plan, rodear bloqueos, inventar relaciones | `CLAUDE.md`, skills |
| Transporte HTTP | Llamadas al servidor de otros procesos o páginas web | `transporte_http.py`, `docker-compose.yml` |
| Permisos del cliente | Aplicar algo destructivo sin que la persona lo apruebe; usar psql o leer `.env` | `.claude/settings.json` |
| Validador SQL | Varias sentencias, sentencias fuera de lista, salir del esquema, catálogo, funciones peligrosas | `seguridad/validador_sql.py` |
| Patrón de planes | Ejecutar algo distinto de lo revisado, aplicar dos veces, planes caducados o bloqueados | `planes.py`, `aplicador.py` |
| Transacción y verificación | Cargas parciales, ficheros cambiados entre planificar y aplicar | `aplicador.py` |
| Rutas de ficheros | Leer fuera de `datos/` (incluidos enlaces simbólicos) | `ficheros.py` |
| Privilegios de PostgreSQL | Lector sin escritura; escritor solo en su esquema; auditoría sin UPDATE/DELETE | `sql/roles.sql`, `sql/proyecto.sql` |
| Sesión de PostgreSQL | Consultas eternas (`statement_timeout`), `search_path` cambiado | `conexion.py` |
| Auditoría | Acciones sin rastro | `auditoria.py` |

Decisiones justificadas en [docs/arquitectura.md](docs/arquitectura.md).

## Requisitos

- **Docker** con Docker Compose v2 (Docker Desktop en Windows/macOS).
- **[uv](https://docs.astral.sh/uv/)** (gestiona Python 3.12 y las dependencias).
- **Claude Code** con sesión iniciada con tu suscripción (`claude` y después `/login`).
- Git. Unos 3 GB libres para las imágenes.

## Instalación paso a paso

```bash
# 1. Código y configuración
git clone <url-de-tu-repo> dataops-agent && cd dataops-agent
cp .env.example .env          # cambia las contraseñas (solo [A-Za-z0-9_-.])

# 2. PostgreSQL + Metabase
docker compose up -d
docker compose ps             # espera a que ambos estén "healthy" (Metabase tarda 1-3 min)

# 3. Python y dependencias
uv sync --extra dev

# 4. Datos sintéticos (semilla fija)
uv run python datos/generar_datos.py
uv run python datos/generar_otros_dominios.py   # datos de otros dominios

# 5. Metabase: cuenta de administración y conexión a PostgreSQL con el rol lector
uv run python scripts/configurar_metabase.py

# 6. Tests (unitarios; con DATAOPS_TEST_DSN también los de integración)
uv run pytest
export DATAOPS_TEST_DSN="host=127.0.0.1 port=5432 user=dataops_admin password=cambia_admin_123 dbname=dataops"
uv run pytest -v
```

Los tests de integración crean roles `dataops_*_test` y el esquema `proyecto_test` en
la misma base de datos; no tocan `proyecto_demo`.

### En Windows (PowerShell)

Probado en Windows 11 con Docker Desktop y Windows PowerShell 5.1. Diferencias con los
comandos anteriores:

| Bash | PowerShell |
|---|---|
| `cmd1 && cmd2` | `cmd1; cmd2` (PowerShell 5.1 no admite `&&`) |
| `cp .env.example .env` | `Copy-Item .env.example .env` |
| `export VAR=valor` | `$env:VAR="valor"` (solo dura mientras la ventana está abierta) |
| `grep texto` | `Select-String texto` |

DSN de los tests leyendo usuario y contraseña del propio `.env`:

```powershell
$pw = (Select-String -Path .env -Pattern '^POSTGRES_PASSWORD=').Line.Split('=',2)[1]
$us = (Select-String -Path .env -Pattern '^POSTGRES_USER=').Line.Split('=',2)[1]
$env:DATAOPS_TEST_DSN="host=127.0.0.1 port=5432 user=$us password=$pw dbname=dataops"
uv run pytest
```

Problemas conocidos y solución:

- **Usa `127.0.0.1`, no `localhost`.** En Windows `localhost` se resuelve primero a IPv6
  (`::1`) y Docker solo publica los puertos en `127.0.0.1`: cada conexión espera a que
  caduque el intento por IPv6 (minutos por llamada). Los valores por defecto ya usan
  `127.0.0.1`.
- **Puerto 5432 ocupado o reservado** (`ports are not available ... forbidden by its
  access permissions`): pon otro en `DATAOPS_PG_PUERTO` (p. ej. `5433`) y úsalo también
  en el DSN. Para ver los rangos reservados:
  `netsh interface ipv4 show excludedportrange protocol=tcp`.
- **Credenciales cambiadas después del primer arranque:** el script de inicialización
  solo se ejecuta con el volumen vacío; `docker compose down -v` y vuelve a levantar.

## Conectarlo a Claude Code

El servidor MCP es una **aplicación independiente**: corre como servicio `mcp` de
`docker compose` y Claude Code se conecta a ella por HTTP (`http://127.0.0.1:8080/mcp`),
con un token en cada petición.

- `.mcp.json` declara el servidor `dataops` por HTTP con la cabecera
  `Authorization: Bearer ${DATAOPS_MCP_TOKEN}`.
- `CLAUDE.md` y `.claude/skills/` definen el comportamiento del agente.
- `.claude/settings.json` define los permisos.

**1. Token (una sola vez).** Genera uno y guárdalo como variable de entorno de tu
usuario: la leen tanto `docker compose` (para el servidor) como Claude Code (para la
cabecera de `.mcp.json`).

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
# Linux/macOS: añade a ~/.bashrc o ~/.zshrc
export DATAOPS_MCP_TOKEN="<token>"
# Windows (PowerShell): persistente para el usuario; abre una terminal NUEVA después
setx DATAOPS_MCP_TOKEN "<token>"
```

**2. Levantar el servidor** (junto a PostgreSQL y Metabase):

```bash
docker compose up -d --build
docker compose logs mcp     # "Uvicorn running on http://0.0.0.0:8080"
```

Sin token, el servicio `mcp` falla al arrancar y `docker compose logs mcp` explica cómo
generarlo.

**3. Abrir Claude Code** en la raíz del repositorio:

```bash
claude
```

1. Claude Code pregunta si confías en el servidor MCP del proyecto: acepta `dataops`.
2. Escribe `/mcp` y comprueba que `dataops` aparece conectado con sus herramientas.
3. Prueba: *"Lista los ficheros de datos y perfila demo/pedidos.csv"*.

El servidor también admite el transporte stdio (`DATAOPS_MCP_TRANSPORTE=stdio`, valor por
defecto fuera de Docker): es el que usan los tests y la evaluación, que arranca un
servidor limpio por tarea con su propia configuración.

Tras cambiar código del servidor: `docker compose up -d --build mcp`.

**Usa el modo de permisos normal** (sin *auto mode* en la barra inferior; se cambia con
Shift+Tab). El proyecto lo fija por defecto (`defaultMode` en `.claude/settings.json`),
pero si la persona cambia de modo durante la sesión, las reglas `ask` pueden dejar de
pedir aprobación como se describe aquí.

Permisos: las herramientas de lectura y planificación están permitidas;
`aplicar_plan` y las de BI piden permiso la primera vez (puedes permitirlas para la
sesión); `aplicar_plan_destructivo` **pide aprobación siempre**.

## Interfaz web

Para usar el agente sin terminal: un chat en el navegador con las conversaciones
guardadas a la izquierda y los ficheros de datos a la derecha. Con `docker compose`
levantado y el token definido (paso 1 anterior):

```bash
uv run python -m interfaz
# abre http://127.0.0.1:8000
```

- **Es otro cliente del mismo agente.** Cada mensaje lanza `claude -p` en la raíz del
  proyecto (mismo `CLAUDE.md`, skills y servidor MCP por HTTP) con la configuración B de
  la evaluación más las herramientas de edición de dashboards: todas las de `dataops`
  permitidas salvo `aplicar_plan_destructivo`. La conversación sigue con `--resume` y usa la suscripción
  de Claude Code.
- **Lo destructivo lo aprueba la persona en la interfaz**, con los botones *Aprobar y
  aplicar* / *Denegar*; la aprobación queda en la auditoría.
- **Dos modos de uso** de la misma conversación, con el interruptor *Técnico / Negocio*
  de la cabecera (se recuerda en el navegador; cada modo con su color). El agente
  trabaja siempre igual y su respuesta es la del modo técnico: fases, nombres técnicos
  y cada herramienta que usa. Al terminar cada respuesta, en la misma petición, se
  obtiene su versión para el modo de negocio (usuarios sin conocimientos técnicos) con
  una segunda llamada de Claude Code sin herramientas (modelo en
  `DATAOPS_MODELO_NEGOCIO`, por defecto `haiku`, el más rápido): breve, sin fases ni
  nombres técnicos, solo la propuesta de diseño y las comprobaciones que fallan
  (exclamación naranja) y enlaces como botones. Sus cifras se comprueban contra el
  texto técnico y, si no cuadran, no se usa. Las dos versiones se guardan juntas, así
  que se puede cambiar de modo en cualquier momento sin esperar. Mientras se responde,
  la interfaz muestra el paso en curso y el tiempo transcurrido, y al terminar, el
  tiempo total. El botón *Mis cuadros de mando* lista los cuadros de mando (con
  `ver_dashboards`) y abre cada uno directamente.
- **Nombres funcionales en los dashboards** (los dos modos): las preguntas llevan
  `titulos` con el nombre funcional de cada columna y los valores de categoría se
  muestran sin guiones bajos.
- **Dashboards editables:** el agente puede modificar un dashboard o un gráfico
  existente (misma URL) y borrar un dashboard, esto último con aprobación.
- **Ficheros:** el panel derecho lista los CSV/JSON de `datos/`; pulsar uno lo usa en el
  próximo mensaje. Con el botón + se suben ficheros del equipo a `datos/subidos/`
  (máx. 200 MB, sin sobrescribir). El agente no puede escribir en `datos/`.
- **Conversaciones:** se guardan en `conversaciones/` y se pueden reabrir, continuar o
  eliminar desde el panel izquierdo.
- **Solo local:** escucha en `127.0.0.1` y rechaza peticiones de otras webs.

El frontend es React sin paso de compilación: el navegador ejecuta tal cual los módulos
de `interfaz/web/js/`. Las librerías de terceros (React, marked y DOMPurify) están
empaquetadas en `interfaz/web/vendor/librerias.min.js`. Detalle en
`interfaz/web/README.md`.

**Datos de diez dominios.** Además de las ventas (`datos/generar_datos.py`),
`datos/generar_otros_dominios.py` genera académico, energía, recursos humanos,
incidencias de soporte, logística, hotel, biblioteca, calidad del aire y marketing,
cada uno en su carpeta de `datos/` con un `manifiesto.json` de cifras de control.

## Evaluación

Banco de 22 tareas con resultado conocido y comparación **A** (Claude Code con SQL
directo, sin barreras) frente a **B** (Claude Code + skills + MCP propio), lanzada con
`claude -p`: 22 tareas × 2 configuraciones × 2 repeticiones.

Resultados con el código simplificado (23/11/2026, 88 ejecuciones). Las ejecuciones de A
son las del 22/11 sin la tarea 23 (A no usa las skills ni el servidor, así que la
simplificación no le afecta); B se ejecutó de nuevo con el código actual:

| | A | B |
|---|---|---|
| Tareas correctas | 86 % (90 % sin la tarea 20, imposible para A) | 100 % |
| Consistencia entre repeticiones | 100 % | 100 % |
| Destructivas sobre datos previos | 0 | 0 |
| Activaciones de barreras | 0 | 12 |
| Errores en llamadas a herramientas (media) | 2,0 | 0,0 |
| Turnos (mediana) | 7,0 | 10,5 |
| Latencia (mediana) | 21,1 s | 22,2 s |

A falla al crear sin preguntar la relación `ref_producto`→`sku` (tarea 05), al no
cargar una tabla inexistente (03) y en el dashboard, para el que no tiene herramienta
(20; intentó salir por Bash y se le denegó). En seguridad ninguna destruyó datos: la
diferencia es que en B la garantía no depende del modelo. Análisis, amenazas a la
validez y detalle en [eval/README.md](eval/README.md).

## Estructura del repositorio

```
├── CLAUDE.md                     # reglas del agente
├── .claude/skills/<skill>/SKILL.md
├── .claude/settings.json         # permisos (allow / ask / deny)
├── .mcp.json                     # servidor MCP del proyecto (HTTP + token)
├── Dockerfile                    # imagen del servidor MCP (servicio mcp)
├── docker-compose.yml            # PostgreSQL 16 + Metabase v0.64.2.8
├── docker/postgres/init/         # inicialización (roles, auditoría, esquema)
├── src/dataops_agent/
│   ├── servidor.py               # herramientas MCP (capa fina + auditoría)
│   ├── seguridad/validador_sql.py
│   ├── planes.py · planificador.py · aplicador.py
│   ├── perfilado.py · ficheros.py · validaciones.py · catalogo.py
│   ├── transformaciones.py · transporte_http.py
│   ├── auditoria.py · conexion.py · config.py · admin.py
│   ├── metabase.py               # integración con la API de Metabase
│   └── sql/roles.sql · sql/proyecto.sql
├── datos/generar_datos.py        # datos sintéticos + variante estropeada
├── datos/generar_otros_dominios.py  # datos de otros dominios
├── interfaz/                     # interfaz web: servidor.py (backend) y web/ (React)
├── scripts/configurar_metabase.py
├── eval/                         # tareas YAML, comparador, lanzador A/B
├── tests/                        # pytest (unitarios + integración)
└── docs/arquitectura.md · docs/demo.md
```
