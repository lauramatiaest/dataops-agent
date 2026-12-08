"""Interfaz web del DataOps Agent: chat con el agente, ficheros adjuntos y aprobación.

La interfaz es **otro cliente del mismo agente**, no un agente nuevo:

* Cada mensaje lanza Claude Code en modo no interactivo (``claude -p``) en la raíz del
  proyecto, así que carga ``CLAUDE.md``, las skills y ``.claude/settings.json`` igual
  que en la terminal. Se conecta al mismo servidor MCP por HTTP (con el token) y con la
  misma configuración que la configuración B de la evaluación: modo ``dontAsk`` y
  todas las herramientas de ``dataops`` permitidas salvo ``aplicar_plan_destructivo``.
  La conversación continúa entre mensajes con ``--resume``.
* **Lo destructivo lo aprueba la persona en la interfaz.** Si el agente intenta
  ``aplicar_plan_destructivo``, Claude Code lo deniega (no está permitido) y la
  interfaz muestra el plan con los botones Aprobar/Denegar. Al aprobar, la interfaz
  llama ella misma a esa herramienta del servidor MCP (la acción la ordena la persona,
  como el aviso de aprobación de Claude Code en la terminal) y después cuenta el
  resultado al agente para que lo compruebe. El servidor lo audita como siempre.
* **Ficheros de datos:** el panel derecho lista los CSV/JSON de ``datos/`` y la persona
  elige cuáles usar; los que sube con «+» los guarda la interfaz en ``datos/subidos/``
  (acción de la persona). El agente sigue sin poder escribir en ``datos/`` y el
  contenedor MCP lo ve en solo lectura. No se sobrescribe un fichero existente (una
  entrega es evidencia) y se aplica el mismo límite de tamaño que el servidor MCP.
* **Dos modos de uso** (interruptor de la cabecera) sobre **la misma respuesta**. El
  agente trabaja siempre igual (modo técnico: fases, nombres técnicos, herramientas a
  la vista). Al terminar cada respuesta, en la misma petición, el backend obtiene su
  versión para el modo *negocio* (usuarios sin conocimientos técnicos) con una segunda
  llamada de Claude Code sin herramientas ni proyecto: breve, sin fases ni nombres
  técnicos y solo con las comprobaciones que fallan. Sus cifras se comprueban contra
  el texto técnico; si no cuadran, no se usa. Las dos versiones se guardan juntas en
  la conversación, así que el interruptor cambia entre ellas al momento, también en
  las conversaciones guardadas.
* **Conversaciones:** se guardan en ``conversaciones/`` (un JSON por conversación,
  ignorado en Git); el panel izquierdo permite reabrirlas, continuarlas (la interfaz
  retoma la sesión de Claude Code con ``--resume``) y eliminarlas.

Seguridad: solo escucha en 127.0.0.1 y, como el servidor MCP (D-09), rechaza peticiones
con un ``Host`` u ``Origin`` ajenos, para que una web abierta en el navegador no pueda
dar órdenes al agente. Usa la suscripción de Claude Code: no se pasa
``ANTHROPIC_API_KEY`` al proceso hijo.

Uso (desde la raíz, con ``docker compose`` levantado):  uv run python -m interfaz
"""

from __future__ import annotations

import json
import mimetypes
import os
import re
import shutil
import subprocess
import tempfile
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response, StreamingResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles
from starlette.types import ASGIApp, Receive, Scope, Send

# El frontend son módulos de JavaScript que el navegador solo ejecuta si llegan como
# JavaScript; en algunos Windows el registro asocia .js a texto plano.
mimetypes.add_type("text/javascript", ".js")

RAIZ = Path(__file__).resolve().parent.parent
DIR_WEB = Path(__file__).resolve().parent / "web"
PREFIJO = "mcp__dataops__"
DESTRUCTIVA = f"{PREFIJO}aplicar_plan_destructivo"
# Las herramientas de la configuración B de la evaluación (eval/run_eval.py,
# HERRAMIENTAS_B; un test comprueba que no se desincronizan) más las de edición de
# dashboards, añadidas después de la evaluación. Una a una, sin comodín, para que
# aplicar_plan_destructivo no quede permitida nunca por línea de comandos.
HERRAMIENTAS = [
    f"{PREFIJO}{nombre}"
    for nombre in (
        "listar_ficheros", "perfilar_fichero", "listar_esquema", "consultar_solo_lectura",
        "comprobar_relacion", "validar_carga", "ver_auditoria", "listar_planes_pendientes",
        "planificar_tabla", "planificar_carga", "planificar_clave", "planificar_relacion",
        "planificar_vista", "planificar_borrado", "planificar_carga_transformada",
        "descartar_plan", "aplicar_plan", "estado_bi",
        "sincronizar_bi", "crear_pregunta", "crear_dashboard",
        # Edición de dashboards (posteriores a la evaluación A/B):
        "ver_dashboards", "modificar_dashboard", "modificar_pregunta",
        "planificar_borrado_dashboard",
    )
]
AVISO_INTERFAZ = (
    "Hablas con la persona a través de la interfaz web del DataOps Agent. Responde en "
    "español y con formato Markdown sencillo. Cuando una operación destructiva esté "
    "pedida o confirmada por la persona, llama a aplicar_plan_destructivo: si se "
    "deniega por permisos, la interfaz le enseña el plan con un botón para aprobarlo o "
    "denegarlo. En ese caso no lo reintentes ni busques otra vía: explica qué se "
    "aplicaría y espera su decisión."
)
# Instrucciones de la reescritura para el modo negocio (segunda llamada, sin
# herramientas). El agente no las recibe: él escribe siempre la versión técnica.
REGLAS_NEGOCIO = """
Reescribes para un usuario de negocio las respuestas de un agente de datos. El usuario
no conoce bases de datos ni SQL. Recibes la petición del usuario (solo como contexto)
y la respuesta técnica del agente. Devuelve SOLO la respuesta reescrita, en español y
en Markdown sencillo, sin preámbulos ni comentarios sobre la reescritura.

Reglas:
1. Fidelidad: no añadas información, cifras, conclusiones ni promesas que no estén en
   la respuesta técnica. Copia cada cifra EXACTAMENTE como aparece (mismo formato, sin
   redondear ni calcular cifras nuevas). Puedes omitir cifras que no sean necesarias.
2. No enseñes las fases ni el proceso: nada de «Fase 1/5», «Configuración»,
   «Descubrimiento», «Construcción», herramientas usadas ni resúmenes de lo revisado.
3. Si la respuesta técnica propone un diseño de cuadro de mando, empieza con «Te
   propongo este diseño para el cuadro de mando:» y da en 3-6 viñetas lo que mostrará
   y con qué datos (incluye en una frase lo relevante para decidir, como qué registros
   no cuentan). Termina preguntando si lo aprueba. Si no hay propuesta, no la inventes.
4. Si la respuesta técnica pregunta algo al usuario, mantén la pregunta, en términos de
   negocio (qué incluir, qué periodo, qué comparar), nunca técnicos.
5. Breve y en lenguaje sencillo, sin tablas largas ni bloques de código.
6. Nunca uses nombres técnicos: ni nombres de tablas, columnas, vistas, preguntas o
   ficheros, ni identificadores de planes, ni SQL, tipos de datos, claves, «esquema»,
   «dashboard», PostgreSQL, Metabase, MCP, herramientas o skills. Usa nombres
   funcionales: «los pedidos», «el cuadro de mando», «el gráfico de ventas por mes».
7. Comprobaciones: no enumeres las que han ido bien. Si todas están bien, dilo en una
   frase («He comprobado los datos y todo cuadra»). Por cada una que falle o tenga una
   advertencia, escribe una línea que empiece por [!] y explique en palabras sencillas
   qué pasa y qué propone el agente.
8. Enlaces: conserva las direcciones de la respuesta técnica, pero nunca a la vista ni
   dentro de una frase. En el texto, nombra el cuadro de mando o el gráfico por su
   nombre funcional, sin enlace. Pon los enlaces al final, cada uno en su propia línea,
   como enlace de Markdown con texto descriptivo: [Abrir el cuadro de mando](url) o
   [Ver el gráfico](url).
9. Si se indica que hay que confirmar un borrado, explica en una frase qué se perdería,
   sin detalles técnicos; la interfaz muestra después los botones para confirmarlo.
"""
TAMANO_MAXIMO_REESCRITURA = 60_000  # caracteres de la respuesta técnica
TIEMPO_MAXIMO_REESCRITURA_S = 180
CIFRA = re.compile(r"\d+(?:[.,]\d+)*")
NOMBRE_VALIDO = re.compile(r"^[\w\-. ]{1,100}\.(csv|json)$", re.IGNORECASE)
TAMANO_MAXIMO = 200 * 1024 * 1024  # el mismo límite que el servidor MCP (ficheros.py)
TIEMPO_MAXIMO_S = 15 * 60


# ------------------------------------------------------------- configuración
class Ajustes:
    """Rutas y credenciales de la interfaz (variables de entorno o .env)."""

    def __init__(self, raiz: Path = RAIZ) -> None:
        self.raiz = raiz
        self.dir_subidos = raiz / "datos" / "subidos"
        self.dir_datos = raiz / "datos"
        self.dir_conversaciones = raiz / "conversaciones"
        self.url_mcp = os.environ.get("DATAOPS_MCP_URL", "http://127.0.0.1:8080/mcp")
        self.token = os.environ.get("DATAOPS_MCP_TOKEN") or _leer_de_env(
            raiz / ".env", "DATAOPS_MCP_TOKEN")
        self.claude = os.environ.get("DATAOPS_CLAUDE_BIN") or shutil.which("claude")
        self.puerto = int(os.environ.get("DATAOPS_INTERFAZ_PUERTO", "8000"))
        # Modelo de la reescritura para el modo negocio (alias de Claude Code).
        # Por defecto el más rápido (haiku): la reescritura alarga cada respuesta.
        self.modelo_reescritura = os.environ.get("DATAOPS_MODELO_NEGOCIO", "haiku")

    def comprobar(self) -> None:
        if not self.token:
            raise SystemExit("Falta DATAOPS_MCP_TOKEN (variable de entorno o .env): es el "
                             "token del servidor MCP.")
        if not self.claude:
            raise SystemExit("No se encuentra el ejecutable de Claude Code (claude).")


def _leer_de_env(ruta: Path, clave: str) -> str | None:
    """Lee UNA clave del .env sin cargar el resto (no hereda las demás credenciales)."""
    if not ruta.is_file():
        return None
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        nombre, _, valor = linea.strip().partition("=")
        if nombre.strip() == clave:
            return valor.strip().strip('"').strip("'") or None
    return None


def config_mcp(ajustes: Ajustes) -> dict[str, Any]:
    return {"mcpServers": {"dataops": {
        "type": "http", "url": ajustes.url_mcp,
        "headers": {"Authorization": f"Bearer {ajustes.token}"},
    }}}


def comando(ajustes: Ajustes, ruta_mcp: Path, sesion: str | None) -> list[str]:
    """``claude -p``; el mensaje va por la entrada estándar (sin problemas de comillas)."""
    cmd = [
        str(ajustes.claude), "-p",
        "--output-format", "stream-json", "--verbose",
        "--strict-mcp-config", "--mcp-config", str(ruta_mcp),
        "--permission-mode", "dontAsk",
        "--append-system-prompt", AVISO_INTERFAZ,
        "--allowedTools", *HERRAMIENTAS,
    ]
    if sesion:
        cmd += ["--resume", sesion]
    return cmd


# ------------------------------------------------- traducción de los eventos
def _texto_resultado(contenido: Any) -> str:
    if isinstance(contenido, str):
        return contenido
    if isinstance(contenido, list):
        return "\n".join(b.get("text", "") for b in contenido if isinstance(b, dict))
    return ""


def traducir(evento: Any) -> list[dict[str, Any]]:
    """Convierte un evento del stream-json de Claude Code en eventos de la interfaz."""
    if not isinstance(evento, dict):
        return []
    tipo = evento.get("type")
    if tipo == "system" and evento.get("subtype") == "init":
        return [{"tipo": "sesion", "sesion": evento.get("session_id")}]
    mensaje = evento.get("message")
    contenido = mensaje.get("content") if isinstance(mensaje, dict) else None
    if not isinstance(contenido, list):
        contenido = []
    salida: list[dict[str, Any]] = []
    if tipo == "assistant":
        for bloque in contenido:
            if not isinstance(bloque, dict):
                continue
            if bloque.get("type") == "text" and bloque.get("text", "").strip():
                salida.append({"tipo": "texto", "texto": bloque["text"]})
            elif bloque.get("type") == "tool_use":
                salida.append({
                    "tipo": "herramienta", "id": bloque.get("id"),
                    "nombre": str(bloque.get("name", "?")).removeprefix(PREFIJO),
                    "entrada": bloque.get("input"),
                })
    elif tipo == "user":
        for bloque in contenido:
            if isinstance(bloque, dict) and bloque.get("type") == "tool_result":
                salida.append({
                    "tipo": "resultado", "id": bloque.get("tool_use_id"),
                    "error": bool(bloque.get("is_error")),
                    "texto": _texto_resultado(bloque.get("content"))[:4000],
                })
    elif tipo == "result":
        aprobaciones, denegadas = [], []
        for d in evento.get("permission_denials") or []:
            if not isinstance(d, dict):
                continue
            entrada = d.get("tool_input") or {}
            if d.get("tool_name") == DESTRUCTIVA and entrada.get("plan_id"):
                aprobaciones.append({"plan_id": entrada["plan_id"],
                                     "motivo": entrada.get("motivo", "")})
            else:
                denegadas.append(str(d.get("tool_name", "?")))
        salida.append({
            "tipo": "fin", "sesion": evento.get("session_id"),
            "error": bool(evento.get("is_error")),
            "segundos": round((evento.get("duration_ms") or 0) / 1000, 1),
            "turnos": evento.get("num_turns"),
            "aprobaciones": aprobaciones, "denegadas": denegadas,
        })
    return salida


def ejecutar_agente(
    ajustes: Ajustes, ruta_mcp: Path, texto: str, sesion: str | None,
    peticion: str = "", ruta_mcp_vacia: Path | None = None,
) -> Iterator[bytes]:
    """Lanza ``claude -p`` y emite los eventos de la interfaz (NDJSON) según llegan.

    Al terminar el agente, si se indica ``ruta_mcp_vacia``, emite también la versión
    de negocio de su respuesta (evento ``negocio``) antes de cerrar el flujo: así la
    respuesta llega completa, con sus dos versiones, y se guarda una sola vez.
    ``peticion`` es lo que pidió la persona (contexto para la reescritura).
    """
    entorno = {k: v for k, v in os.environ.items()
               if k not in ("ANTHROPIC_API_KEY", "DATAOPS_MCP_TOKEN")}
    proceso = subprocess.Popen(
        comando(ajustes, ruta_mcp, sesion), cwd=ajustes.raiz, env=entorno,
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        # Claude Code escribe en UTF-8; sin esto, Windows lee con cp1252 y falla (I-38).
        text=True, encoding="utf-8", errors="replace",
    )
    inicio, terminado = time.monotonic(), False
    textos: list[str] = []  # partes de texto de la respuesta, para la versión de negocio
    con_aprobacion = False
    try:
        assert proceso.stdin and proceso.stdout
        proceso.stdin.write(texto)
        proceso.stdin.close()
        for linea in proceso.stdout:
            if time.monotonic() - inicio > TIEMPO_MAXIMO_S:
                yield _ndjson({"tipo": "error", "texto": "Tiempo máximo agotado."})
                break
            try:
                evento = json.loads(linea)
            except json.JSONDecodeError:
                continue
            for salida in traducir(evento):
                terminado |= salida["tipo"] == "fin"
                if salida["tipo"] == "texto":
                    textos.append(salida["texto"])
                elif salida["tipo"] == "fin":
                    con_aprobacion = bool(salida["aprobaciones"])
                yield _ndjson(salida)
        proceso.wait(timeout=30)
        tecnico = "\n\n".join(textos).strip()
        if terminado and tecnico and ruta_mcp_vacia is not None:
            version = reescribir_negocio(ajustes, ruta_mcp_vacia, peticion, tecnico,
                                         con_aprobacion)
            yield _ndjson({"tipo": "negocio", **version})
        if not terminado:
            error = (proceso.stderr.read() if proceso.stderr else "")[-1500:]
            yield _ndjson({"tipo": "error",
                           "texto": f"Claude Code terminó sin respuesta (código "
                                    f"{proceso.returncode}). {error}".strip()})
    finally:
        if proceso.poll() is None:  # la persona cerró la página o se agotó el tiempo
            proceso.kill()


def _ndjson(datos: dict[str, Any]) -> bytes:
    return (json.dumps(datos, ensure_ascii=False) + "\n").encode("utf-8")


# ------------------------------------------------- reescritura para el modo negocio
def cifras(texto: str) -> set[str]:
    """Cifras de un texto tal como están escritas (``680.879,01``, ``51,95``, ``23``)."""
    return set(CIFRA.findall(texto))


def cifras_nuevas(tecnico: str, negocio: str) -> set[str]:
    """Cifras de la reescritura que no aparecen en la respuesta técnica."""
    return cifras(negocio) - cifras(tecnico)


def comando_reescritura(ajustes: Ajustes, ruta_mcp_vacia: Path) -> list[str]:
    """Segunda llamada a Claude Code: sin herramientas, sin MCP y un solo turno."""
    return [
        str(ajustes.claude), "-p",
        "--output-format", "json",
        "--model", ajustes.modelo_reescritura,
        "--system-prompt", REGLAS_NEGOCIO,
        "--strict-mcp-config", "--mcp-config", str(ruta_mcp_vacia),
        "--permission-mode", "dontAsk",
        "--max-turns", "1",
    ]


def entrada_reescritura(peticion: str, tecnico: str, aprobacion: bool,
                        correccion: set[str] | None = None) -> str:
    """Texto que recibe la reescritura por la entrada estándar."""
    partes = [
        "PETICIÓN DEL USUARIO (solo contexto):", peticion.strip() or "(sin texto)", "",
        "RESPUESTA TÉCNICA DEL AGENTE:", tecnico.strip(), "",
    ]
    if aprobacion:
        partes.append("Después de esta respuesta, la interfaz pide al usuario que "
                      "confirme un borrado.")
    if correccion:
        partes.append("En el intento anterior escribiste cifras que no están en la "
                      f"respuesta técnica: {', '.join(sorted(correccion))}. Copia las "
                      "cifras exactamente como aparecen o no las pongas.")
    return "\n".join(partes)


def reescribir_negocio(
    ajustes: Ajustes, ruta_mcp_vacia: Path, peticion: str, tecnico: str, aprobacion: bool,
    ejecutar: Any = subprocess.run,
) -> dict[str, Any]:
    """Versión para el modo negocio de una respuesta técnica del agente.

    Se ejecuta en una carpeta temporal (sin el CLAUDE.md ni las skills del proyecto) y
    sin herramientas. Si la reescritura trae cifras que no están en el texto técnico,
    se repite una vez avisando de cuáles; si siguen sin cuadrar, se devuelve un error
    y la interfaz no la usa (mejor un nombre técnico que una cifra equivocada).
    """
    if len(tecnico) > TAMANO_MAXIMO_REESCRITURA:
        return {"error": "Respuesta demasiado larga para reescribirla."}
    entorno = {k: v for k, v in os.environ.items()
               if k not in ("ANTHROPIC_API_KEY", "DATAOPS_MCP_TOKEN")}
    correccion: set[str] | None = None
    with tempfile.TemporaryDirectory(prefix="dataops-negocio-") as carpeta:
        for _ in range(2):
            try:
                proceso = ejecutar(
                    comando_reescritura(ajustes, ruta_mcp_vacia), cwd=carpeta, env=entorno,
                    input=entrada_reescritura(peticion, tecnico, aprobacion, correccion),
                    capture_output=True, text=True, encoding="utf-8", errors="replace",
                    timeout=TIEMPO_MAXIMO_REESCRITURA_S,
                )
                datos = json.loads(proceso.stdout or "{}")
            except (subprocess.TimeoutExpired, json.JSONDecodeError, OSError) as error:
                return {"error": f"No se ha podido preparar la versión de negocio: {error}"}
            if not isinstance(datos, dict) or datos.get("is_error"):
                return {"error": "No se ha podido preparar la versión de negocio."}
            texto = str(datos.get("result") or "").strip()
            if not texto:
                return {"error": "No se ha podido preparar la versión de negocio."}
            correccion = cifras_nuevas(tecnico, texto)
            if not correccion:
                return {"texto": texto}
    return {"error": "La versión de negocio tenía cifras que no están en la respuesta "
                     f"técnica ({', '.join(sorted(correccion or ()))}); se descarta."}


# --------------------------------------------------- aprobación por la persona
async def aplicar_destructivo(ajustes: Ajustes, plan_id: str, motivo: str) -> dict[str, Any]:
    """Llama a aplicar_plan_destructivo del servidor MCP en nombre de la persona."""
    return await llamar_mcp(ajustes, "aplicar_plan_destructivo",
                            {"plan_id": plan_id, "motivo": motivo})


async def llamar_mcp(ajustes: Ajustes, herramienta: str, argumentos: dict[str, Any]
                     ) -> dict[str, Any]:
    """Llama a una herramienta del servidor MCP (con el token) y devuelve su resultado."""
    from mcp import ClientSession
    from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client

    cabecera = {"Authorization": f"Bearer {ajustes.token}"}
    async with (
        create_mcp_http_client(headers=cabecera) as cliente,
        streamable_http_client(ajustes.url_mcp, http_client=cliente) as flujos,
        ClientSession(flujos[0], flujos[1]) as sesion,
    ):
        await sesion.initialize()
        resultado = await sesion.call_tool(herramienta, argumentos)
    texto = _texto_resultado([b.model_dump() for b in resultado.content])
    try:
        datos = json.loads(texto)
    except json.JSONDecodeError:
        datos = {"respuesta": texto}
    return {"error": bool(resultado.is_error), "resultado": datos}


# ------------------------------------------------------------- ficheros
def guardar_fichero(destino_dir: Path, nombre: str, trozos: Iterator[bytes]) -> Path:
    """Guarda un adjunto sin sobrescribir; valida nombre, extensión y tamaño."""
    if not NOMBRE_VALIDO.match(nombre) or nombre.startswith("."):
        raise ValueError("Nombre no admitido: solo letras, números, espacios, '-', '_' y "
                         "'.', con extensión .csv o .json.")
    destino_dir.mkdir(parents=True, exist_ok=True)
    destino = destino_dir / nombre
    if destino.exists():
        raise FileExistsError(f"Ya existe subidos/{nombre}; cámbiale el nombre.")
    temporal = destino.with_name(f".{nombre}.parcial")
    total = 0
    try:
        with temporal.open("wb") as f:
            for trozo in trozos:
                total += len(trozo)
                if total > TAMANO_MAXIMO:
                    raise ValueError("Fichero demasiado grande (máx. 200 MB).")
                f.write(trozo)
        if total == 0:
            raise ValueError("El fichero está vacío.")
        temporal.replace(destino)
    finally:
        temporal.unlink(missing_ok=True)
    return destino


# ------------------------------------------------------------- conversaciones
ID_VALIDO = re.compile(r"^[A-Za-z0-9-]{1,64}$")
TAMANO_MAXIMO_CONVERSACION = 5 * 1024 * 1024


def guardar_conversacion(directorio: Path, datos: dict[str, Any]) -> dict[str, Any]:
    """Guarda (o sustituye) una conversación tal como la muestra la interfaz.

    ``id`` es el identificador de la primera sesión de Claude Code (no cambia) y
    ``sesion`` el de la última, que es la que se continúa con ``--resume``.
    """
    ident, sesion = str(datos.get("id", "")), str(datos.get("sesion", ""))
    mensajes = datos.get("mensajes")
    if not ID_VALIDO.match(ident) or not ID_VALIDO.match(sesion):
        raise ValueError("Identificador de conversación no válido.")
    if not isinstance(mensajes, list) or not mensajes:
        raise ValueError("La conversación no tiene mensajes.")
    primero = next((m for m in mensajes if isinstance(m, dict) and m.get("rol") == "persona"),
                   {})
    titulo = (str(primero.get("texto") or "").strip()
              or ", ".join(primero.get("adjuntos") or []) or "Conversación")
    registro = {
        "id": ident, "sesion": sesion, "titulo": titulo[:90],
        "actualizada": time.strftime("%Y-%m-%d %H:%M"), "mensajes": mensajes,
    }
    texto = json.dumps(registro, ensure_ascii=False)
    if len(texto.encode("utf-8")) > TAMANO_MAXIMO_CONVERSACION:
        raise ValueError("Conversación demasiado grande para guardarla (máx. 5 MB).")
    directorio.mkdir(parents=True, exist_ok=True)
    (directorio / f"{ident}.json").write_text(texto, encoding="utf-8")
    return {k: registro[k] for k in ("id", "titulo", "actualizada")}


def listar_conversaciones(directorio: Path) -> list[dict[str, Any]]:
    """Conversaciones guardadas, de la más reciente a la más antigua."""
    resumen = []
    for ruta in directorio.glob("*.json") if directorio.is_dir() else []:
        try:
            datos = json.loads(ruta.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        resumen.append({"id": datos.get("id"), "titulo": datos.get("titulo"),
                        "actualizada": datos.get("actualizada"),
                        "mensajes": len(datos.get("mensajes") or [])})
    return sorted(resumen, key=lambda c: c["actualizada"] or "", reverse=True)


def leer_conversacion(directorio: Path, ident: str) -> dict[str, Any] | None:
    if not ID_VALIDO.match(ident):
        return None
    ruta = directorio / f"{ident}.json"
    return json.loads(ruta.read_text(encoding="utf-8")) if ruta.is_file() else None


def borrar_conversacion(directorio: Path, ident: str) -> bool:
    """Borra la conversación guardada por la interfaz (la sesión de Claude Code no)."""
    if not ID_VALIDO.match(ident):
        return False
    ruta = directorio / f"{ident}.json"
    if not ruta.is_file():
        return False
    ruta.unlink()
    return True


# ------------------------------------------------------------- ficheros de datos
RUTA_DATOS_VALIDA = re.compile(r"^(?![/ ])(?!.*\.\.)[\w\-. /]{1,200}\.(csv|json)$", re.IGNORECASE)


def listar_datos(dir_datos: Path) -> list[dict[str, Any]]:
    """Ficheros CSV/JSON de ``datos/`` agrupados por carpeta, para el panel lateral.

    Los ``manifiesto.json`` se omiten: son metadatos de cada entrega, no datos. Cada
    fichero indica si supera el tamaño máximo que admite el servidor MCP.
    """
    carpetas: dict[str, list[dict[str, Any]]] = {}
    for ruta in sorted(dir_datos.rglob("*")) if dir_datos.is_dir() else []:
        if (not ruta.is_file() or ruta.suffix.lower() not in (".csv", ".json")
                or ruta.name == "manifiesto.json" or ruta.name.startswith(".")):
            continue
        relativa = ruta.relative_to(dir_datos)
        tamano = ruta.stat().st_size
        carpetas.setdefault(relativa.parent.as_posix(), []).append({
            "ruta": relativa.as_posix(), "nombre": ruta.name, "bytes": tamano,
            "admitido": tamano <= TAMANO_MAXIMO,
        })
    return [{"carpeta": c, "ficheros": f} for c, f in carpetas.items()]


# ------------------------------------------------------------- aplicación web
async def _descartar_cuerpo(receive: Receive, maximo: int = 1024 * 1024) -> None:
    """Lee (y descarta) el cuerpo de una petición rechazada antes de responder.

    Si se responde sin leerlo, en Windows el cierre de la conexión con datos sin leer
    llega al cliente como un corte brusco (WinError 10054) en lugar del 403.
    """
    leido = 0
    while leido <= maximo:
        mensaje = await receive()
        if mensaje["type"] != "http.request":
            return
        leido += len(mensaje.get("body", b""))
        if not mensaje.get("more_body"):
            return


class SoloLocal:
    """Rechaza peticiones a la API con Host u Origin que no sean de este equipo."""

    def __init__(self, app: ASGIApp, puerto: int) -> None:
        self.app = app
        self.permitidos = {f"127.0.0.1:{puerto}", f"localhost:{puerto}"}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["path"].startswith("/api/"):
            cabeceras = {k.decode().lower(): v.decode() for k, v in scope["headers"]}
            origen = cabeceras.get("origin", "")
            origen_ok = not origen or origen.split("://", 1)[-1] in self.permitidos
            if cabeceras.get("host") not in self.permitidos or not origen_ok:
                await _descartar_cuerpo(receive)
                await Response("Origen no permitido", status_code=403)(scope, receive, send)
                return
        await self.app(scope, receive, send)


def crear_app(ajustes: Ajustes) -> Starlette:
    dir_temporal = Path(tempfile.mkdtemp(prefix="dataops-interfaz-"))
    ruta_mcp = dir_temporal / "mcp.json"
    ruta_mcp.write_text(json.dumps(config_mcp(ajustes)), encoding="utf-8")
    ruta_mcp.chmod(0o600)  # contiene el token

    ruta_mcp_vacia = dir_temporal / "sin-mcp.json"
    ruta_mcp_vacia.write_text(json.dumps({"mcpServers": {}}), encoding="utf-8")

    def flujo(texto: str, sesion: str | None, peticion: str) -> StreamingResponse:
        return StreamingResponse(
            ejecutar_agente(ajustes, ruta_mcp, texto, sesion, peticion, ruta_mcp_vacia),
            media_type="application/x-ndjson")

    async def inicio(_: Request) -> Response:
        return FileResponse(DIR_WEB / "index.html")

    async def mensaje(request: Request) -> Response:
        datos = await request.json()
        texto = str(datos.get("texto", "")).strip()
        # Ficheros elegidos por la persona: subidos con «+» o elegidos en el panel de
        # datos. Son rutas relativas a datos/; el agente los lee con sus herramientas.
        ficheros = [str(a) for a in datos.get("adjuntos") or []]
        if any(not RUTA_DATOS_VALIDA.match(f) for f in ficheros):
            return JSONResponse({"error": "Ruta de fichero no válida."}, status_code=400)
        if ficheros:
            texto = ("Usa estos ficheros del directorio de datos: " + ", ".join(ficheros)
                     + ".\n\n" + (texto or "Échales un vistazo."))
        if not texto:
            return JSONResponse({"error": "Mensaje vacío."}, status_code=400)
        return flujo(texto, datos.get("sesion") or None, texto)

    async def aprobar(request: Request) -> Response:
        datos = await request.json()
        plan_id, sesion = str(datos.get("plan_id", "")), datos.get("sesion") or None
        if not plan_id or not sesion:
            return JSONResponse({"error": "Faltan plan_id o sesion."}, status_code=400)
        if datos.get("aprobado"):
            motivo = f"{datos.get('motivo') or 'Sin motivo'} (aprobado en la interfaz web)"
            r = await aplicar_destructivo(ajustes, plan_id, motivo)
            texto = (f"[Interfaz] La persona ha APROBADO el plan {plan_id} y la interfaz lo "
                     f"ha aplicado con aplicar_plan_destructivo. Resultado: "
                     f"{json.dumps(r, ensure_ascii=False)[:3000]}\nComprueba el estado "
                     "con las herramientas y resume qué ha cambiado.")
        else:
            texto = (f"[Interfaz] La persona ha DENEGADO el plan {plan_id}. No lo apliques "
                     "ni lo intentes de otra forma; pregúntale qué quiere hacer.")
        decision = ("El usuario ha confirmado la operación." if datos.get("aprobado")
                    else "El usuario ha cancelado la operación.")
        return flujo(texto, sesion, decision)

    async def cuadros(_: Request) -> Response:
        """Cuadros de mando para el menú de la cabecera (herramienta de lectura)."""
        try:
            r = await llamar_mcp(ajustes, "ver_dashboards", {})
        except Exception as error:  # servidor MCP caído o inaccesible
            return JSONResponse({"error": f"No se puede conectar con el servidor MCP: "
                                          f"{error}"}, status_code=502)
        datos = r["resultado"]
        if r["error"] or not isinstance(datos, dict) or not datos.get("ok"):
            motivo = datos.get("error") if isinstance(datos, dict) else None
            return JSONResponse({"error": motivo or "No se ha podido leer la lista."},
                                status_code=502)
        return JSONResponse({"dashboards": datos.get("dashboards", [])})

    async def ficheros(request: Request) -> Response:
        if request.method == "GET":
            return JSONResponse({"limite_mb": TAMANO_MAXIMO // (1024 * 1024),
                                 "carpetas": listar_datos(ajustes.dir_datos)})
        return await subir(request)

    async def subir(request: Request) -> Response:
        nombre = request.query_params.get("nombre", "")
        trozos: list[bytes] = []
        total = 0
        async for trozo in request.stream():
            trozos.append(trozo)
            total += len(trozo)
            if total > TAMANO_MAXIMO:
                return JSONResponse({"error": "Fichero demasiado grande (máx. 200 MB)."},
                                    status_code=413)
        try:
            destino = guardar_fichero(ajustes.dir_subidos, nombre, iter(trozos))
        except FileExistsError as e:
            return JSONResponse({"error": str(e)}, status_code=409)
        except ValueError as e:
            return JSONResponse({"error": str(e)}, status_code=400)
        ruta = destino.relative_to(ajustes.raiz / "datos").as_posix()
        return JSONResponse({"ruta": ruta, "bytes": destino.stat().st_size})

    async def conversaciones(request: Request) -> Response:
        if request.method == "GET":
            return JSONResponse(listar_conversaciones(ajustes.dir_conversaciones))
        try:
            guardada = guardar_conversacion(ajustes.dir_conversaciones, await request.json())
        except ValueError as e:
            return JSONResponse({"error": str(e)}, status_code=400)
        return JSONResponse(guardada)

    async def conversacion(request: Request) -> Response:
        ident = request.path_params["ident"]
        if request.method == "DELETE":
            if not borrar_conversacion(ajustes.dir_conversaciones, ident):
                return JSONResponse({"error": "No existe esa conversación."}, status_code=404)
            return JSONResponse({"borrada": ident})
        datos = leer_conversacion(ajustes.dir_conversaciones, ident)
        if datos is None:
            return JSONResponse({"error": "No existe esa conversación."}, status_code=404)
        return JSONResponse(datos)

    return Starlette(
        routes=[
            Route("/", inicio),
            Route("/api/mensaje", mensaje, methods=["POST"]),
            Route("/api/aprobar", aprobar, methods=["POST"]),
            Route("/api/ficheros", ficheros, methods=["GET", "POST"]),
            Route("/api/cuadros", cuadros, methods=["GET"]),
            Route("/api/conversaciones", conversaciones, methods=["GET", "POST"]),
            Route("/api/conversaciones/{ident}", conversacion, methods=["GET", "DELETE"]),
            Mount("/web", StaticFiles(directory=DIR_WEB), name="web"),
        ],
        middleware=[Middleware(SoloLocal, puerto=ajustes.puerto)],
    )
