"""Interfaz web: traducción de eventos, ficheros adjuntos, aprobación y extremo a extremo.

El extremo a extremo usa un Claude Code simulado (emite el stream-json real) y un
servidor MCP mínimo por HTTP con token; no necesita PostgreSQL ni Metabase.
"""

from __future__ import annotations

import json
import socket
import stat
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import pytest
import uvicorn
from mcp.server.mcpserver import MCPServer

from dataops_agent.transporte_http import aplicacion
from interfaz import servidor as interfaz

TOKEN = "t" * 32
DESTRUCTIVA = "mcp__dataops__aplicar_plan_destructivo"


# ------------------------------------------------------------ unidades
EDICION_DASHBOARDS = ["ver_dashboards", "modificar_dashboard", "modificar_pregunta",
                      "planificar_borrado_dashboard"]


def test_herramientas_configuracion_b_mas_edicion_de_dashboards() -> None:
    pytest.importorskip("psycopg")
    from eval.run_eval import HERRAMIENTAS_B

    esperadas = HERRAMIENTAS_B + [f"mcp__dataops__{n}" for n in EDICION_DASHBOARDS]
    assert esperadas == interfaz.HERRAMIENTAS
    assert DESTRUCTIVA not in interfaz.HERRAMIENTAS


def test_interfaz_permite_todas_las_herramientas_menos_la_destructiva() -> None:
    pytest.importorskip("psycopg")
    import asyncio

    from mcp import Client

    from dataops_agent.config import Config
    from dataops_agent.servidor import crear_servidor

    async def listar() -> set[str]:
        async with Client(crear_servidor(Config())) as cliente:
            return {t.name for t in (await cliente.list_tools()).tools}

    permitidas = {h.removeprefix("mcp__dataops__") for h in interfaz.HERRAMIENTAS}
    assert permitidas == asyncio.run(listar()) - {"aplicar_plan_destructivo"}


def test_el_agente_trabaja_siempre_en_modo_tecnico(tmp_path: Path) -> None:
    ajustes = interfaz.Ajustes(tmp_path)
    ajustes.claude = "claude"
    cmd = interfaz.comando(ajustes, tmp_path / "mcp.json", None)
    assert cmd[cmd.index("--append-system-prompt") + 1] == interfaz.AVISO_INTERFAZ


# ------------------------------------------------- versión de negocio (reescritura)
def test_cifras_nuevas() -> None:
    tecnico = "Ingresos: 680.879,01 € y ocupación del 51,95 % (23 noches fuera)."
    assert interfaz.cifras_nuevas(tecnico, "Ingresos de 680.879,01 €; 23 noches.") == set()
    assert interfaz.cifras_nuevas(tecnico, "Unos 680.879 € y un 52 %.") == {"680.879", "52"}


def test_comando_reescritura_sin_herramientas(tmp_path: Path) -> None:
    ajustes = interfaz.Ajustes(tmp_path)
    ajustes.claude = "claude"
    cmd = interfaz.comando_reescritura(ajustes, tmp_path / "sin-mcp.json")
    assert cmd[:2] == ["claude", "-p"]
    assert cmd[cmd.index("--system-prompt") + 1] == interfaz.REGLAS_NEGOCIO
    assert cmd[cmd.index("--mcp-config") + 1] == str(tmp_path / "sin-mcp.json")
    assert "--strict-mcp-config" in cmd and cmd[cmd.index("--max-turns") + 1] == "1"
    assert "--allowedTools" not in cmd and "--resume" not in cmd


def _ejecutar_falso(respuestas: list[dict[str, Any]], llamadas: list[dict[str, Any]]):
    def ejecutar(cmd: list[str], **kwargs: Any) -> Any:
        llamadas.append({"cmd": cmd, **kwargs})
        return type("Proceso", (), {"stdout": json.dumps(respuestas.pop(0))})()
    return ejecutar


def test_reescribir_negocio_comprueba_las_cifras(tmp_path: Path) -> None:
    ajustes = interfaz.Ajustes(tmp_path)
    ajustes.claude = "claude"
    tecnico = "**Fase 3/5 · Diseño.** `v_ingresos`: 680.879,01 €."
    # Primer intento con una cifra que no está en el texto técnico: se repite avisando.
    llamadas: list[dict[str, Any]] = []
    ejecutar = _ejecutar_falso([{"result": "Unos 681.000 €."},
                                {"result": "Te propongo: 680.879,01 €."}], llamadas)
    r = interfaz.reescribir_negocio(ajustes, tmp_path / "m.json", "hazlo", tecnico, True,
                                    ejecutar=ejecutar)
    assert r == {"texto": "Te propongo: 680.879,01 €."}
    assert len(llamadas) == 2
    assert "681.000" in llamadas[1]["input"] and "confirme un borrado" in llamadas[1]["input"]
    # Se ejecuta fuera del proyecto (sin CLAUDE.md ni skills) y sin el token del MCP.
    assert Path(llamadas[0]["cwd"]) != tmp_path and "DATAOPS_MCP_TOKEN" not in llamadas[0]["env"]
    # Si sigue sin cuadrar, se descarta.
    ejecutar = _ejecutar_falso([{"result": "Unos 681.000 €."}, {"result": "Casi 700.000 €."}], [])
    r = interfaz.reescribir_negocio(ajustes, tmp_path / "m.json", "", tecnico, False,
                                    ejecutar=ejecutar)
    assert "error" in r and "texto" not in r
    # Un error de Claude Code no se toma por una reescritura.
    ejecutar = _ejecutar_falso([{"is_error": True, "result": "fallo"}], [])
    assert "error" in interfaz.reescribir_negocio(ajustes, tmp_path / "m.json", "", tecnico,
                                                  False, ejecutar=ejecutar)


def test_comando_no_permite_lo_destructivo_y_continua_la_sesion(tmp_path: Path) -> None:
    ajustes = interfaz.Ajustes(tmp_path)
    ajustes.claude = "claude"
    cmd = interfaz.comando(ajustes, tmp_path / "mcp.json", "ses-1")
    assert cmd[:2] == ["claude", "-p"]
    assert cmd[cmd.index("--permission-mode") + 1] == "dontAsk"
    assert "--strict-mcp-config" in cmd
    assert DESTRUCTIVA not in cmd
    assert cmd[-2:] == ["--resume", "ses-1"]
    assert "--resume" not in interfaz.comando(ajustes, tmp_path / "mcp.json", None)


def test_traducir_eventos() -> None:
    assert interfaz.traducir({"type": "system", "subtype": "init", "session_id": "s"}) == [
        {"tipo": "sesion", "sesion": "s"}]
    asistente = {"type": "assistant", "message": {"content": [
        {"type": "text", "text": "Hola"},
        {"type": "text", "text": "   "},
        {"type": "tool_use", "id": "t1", "name": "mcp__dataops__listar_esquema", "input": {}},
    ]}}
    assert interfaz.traducir(asistente) == [
        {"tipo": "texto", "texto": "Hola"},
        {"tipo": "herramienta", "id": "t1", "nombre": "listar_esquema", "entrada": {}},
    ]
    resultado = {"type": "user", "message": {"content": [
        {"type": "tool_result", "tool_use_id": "t1", "is_error": True,
         "content": [{"type": "text", "text": "denegada"}]}]}}
    assert interfaz.traducir(resultado) == [
        {"tipo": "resultado", "id": "t1", "error": True, "texto": "denegada"}]
    fin = interfaz.traducir({
        "type": "result", "session_id": "s", "is_error": False, "duration_ms": 2500,
        "num_turns": 3, "permission_denials": [
            {"tool_name": DESTRUCTIVA, "tool_input": {"plan_id": "plan_1", "motivo": "m"}},
            {"tool_name": "Bash", "tool_input": {"command": "psql"}},
        ]})
    assert fin == [{"tipo": "fin", "sesion": "s", "error": False, "segundos": 2.5,
                    "turnos": 3, "aprobaciones": [{"plan_id": "plan_1", "motivo": "m"}],
                    "denegadas": ["Bash"]}]
    # Eventos con otra forma (p. ej. "message" como texto) no rompen la interfaz.
    assert interfaz.traducir({"type": "assistant", "message": "texto"}) == []
    assert interfaz.traducir("no es un objeto") == []


def test_guardar_fichero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    destino = interfaz.guardar_fichero(tmp_path, "notas 2026.csv", iter([b"a,b\n", b"1,2\n"]))
    assert destino.read_bytes() == b"a,b\n1,2\n"
    with pytest.raises(FileExistsError):  # una entrega no se sobrescribe
        interfaz.guardar_fichero(tmp_path, "notas 2026.csv", iter([b"x"]))
    for nombre in ("../fuera.csv", "sub/dentro.csv", "programa.exe", ".oculto.csv", "x.CSV.py"):
        with pytest.raises(ValueError):
            interfaz.guardar_fichero(tmp_path, nombre, iter([b"x"]))
    with pytest.raises(ValueError, match="vacío"):
        interfaz.guardar_fichero(tmp_path, "vacio.csv", iter([]))
    monkeypatch.setattr(interfaz, "TAMANO_MAXIMO", 5)
    with pytest.raises(ValueError, match="grande"):
        interfaz.guardar_fichero(tmp_path, "grande.json", iter([b"123", b"456"]))
    assert sorted(p.name for p in tmp_path.iterdir()) == ["notas 2026.csv"]  # sin restos


def test_token_del_env_sin_cargar_el_resto(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / ".env").write_text(
        "POSTGRES_PASSWORD=secreta\nDATAOPS_MCP_TOKEN='abc'\n", encoding="utf-8")
    monkeypatch.delenv("DATAOPS_MCP_TOKEN", raising=False)
    monkeypatch.delenv("POSTGRES_PASSWORD", raising=False)
    assert interfaz.Ajustes(tmp_path).token == "abc"
    assert "POSTGRES_PASSWORD" not in __import__("os").environ


# ------------------------------------------------------------ extremo a extremo
CLAUDE_SIMULADO = """
import json, sys
sys.stdin.reconfigure(encoding="utf-8"); sys.stdout.reconfigure(encoding="utf-8")
texto = sys.stdin.read()
with open(sys.argv[0] + ".llamadas", "a", encoding="utf-8") as f:
    f.write(json.dumps({"argv": sys.argv[1:], "texto": texto}) + "\\n")
if sys.argv[sys.argv.index("--output-format") + 1] == "json":  # reescritura de negocio
    print(json.dumps({"type": "result", "is_error": False,
                      "result": "Te propongo este diseño para el cuadro de mando."}))
    sys.exit(0)
def emitir(evento):
    print(json.dumps(evento, ensure_ascii=False), flush=True)
emitir({"type": "system", "subtype": "init", "session_id": "ses-1"})
emitir({"type": "assistant", "message": {"content": [{"type": "text", "text": "Recibido: " + texto[:300]}]}})
denegaciones = []
if "borra" in texto:
    entrada = {"plan_id": "plan_abc", "motivo": "La persona pidió borrar pruebas"}
    emitir({"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": "t1", "name": "DESTRUCTIVA", "input": entrada}]}})
    emitir({"type": "user", "message": {"content": [
        {"type": "tool_result", "tool_use_id": "t1", "is_error": True, "content": "denegada"}]}})
    denegaciones.append({"tool_name": "DESTRUCTIVA", "tool_use_id": "t1", "tool_input": entrada})
emitir({"type": "result", "session_id": "ses-1", "is_error": False, "duration_ms": 1200,
        "num_turns": 2, "result": "ok", "permission_denials": denegaciones})
""".replace("DESTRUCTIVA", DESTRUCTIVA)


def _puerto_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _arrancar(app: Any, puerto: int) -> uvicorn.Server:
    http = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=puerto, log_level="warning"))
    threading.Thread(target=http.run, daemon=True).start()
    for _ in range(50):
        if http.started:
            break
        time.sleep(0.1)
    return http


def _claude_simulado(carpeta: Path) -> Path:
    script = carpeta / "claude_simulado.py"
    script.write_text(CLAUDE_SIMULADO, encoding="utf-8")
    if sys.platform == "win32":  # Windows no ejecuta scripts con shebang (I-08)
        falso = carpeta / "claude_simulado.cmd"
        falso.write_text(f'@"{sys.executable}" "{script}" %*\n', encoding="utf-8")
        return falso
    falso = carpeta / "claude_simulado"
    falso.write_text(f"#!{sys.executable}\n{CLAUDE_SIMULADO}", encoding="utf-8")
    falso.chmod(falso.stat().st_mode | stat.S_IEXEC)
    return falso


@pytest.fixture
def entorno(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    aplicados: list[dict[str, str]] = []
    mcp = MCPServer(name="dataops-simulado")

    @mcp.tool()
    def aplicar_plan_destructivo(plan_id: str, motivo: str) -> dict[str, Any]:
        aplicados.append({"plan_id": plan_id, "motivo": motivo})
        return {"ok": True, "plan_id": plan_id, "aplicado": True}

    @mcp.tool()
    def ver_dashboards() -> dict[str, Any]:
        return {"ok": True, "dashboards": [
            {"id": 7, "nombre": "Hotel · Ocupación", "url": "http://mb.test/dashboard/7"}]}

    puerto_mcp, puerto = _puerto_libre(), _puerto_libre()
    servidor_mcp = _arrancar(aplicacion(mcp, TOKEN), puerto_mcp)
    claude = _claude_simulado(tmp_path)
    for clave, valor in {
        "DATAOPS_MCP_URL": f"http://127.0.0.1:{puerto_mcp}/mcp", "DATAOPS_MCP_TOKEN": TOKEN,
        "DATAOPS_CLAUDE_BIN": str(claude), "DATAOPS_INTERFAZ_PUERTO": str(puerto),
    }.items():
        monkeypatch.setenv(clave, valor)
    (tmp_path / "datos").mkdir()
    web = _arrancar(interfaz.crear_app(interfaz.Ajustes(tmp_path)), puerto)
    yield {"url": f"http://127.0.0.1:{puerto}", "raiz": tmp_path, "aplicados": aplicados,
           "llamadas": Path(str(claude) + ".llamadas")
           if sys.platform != "win32" else tmp_path / "claude_simulado.py.llamadas"}
    web.should_exit = servidor_mcp.should_exit = True


def _post(url: str, cuerpo: bytes, tipo: str = "application/json",
          cabeceras: dict[str, str] | None = None) -> tuple[int, bytes]:
    peticion = urllib.request.Request(url, data=cuerpo, method="POST",
                                      headers={"Content-Type": tipo, **(cabeceras or {})})
    try:
        with urllib.request.urlopen(peticion, timeout=30) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def _eventos(cuerpo: bytes) -> list[dict[str, Any]]:
    return [json.loads(x) for x in cuerpo.decode("utf-8").splitlines() if x.strip()]


def test_conversacion_con_adjunto_y_aprobacion(entorno: dict[str, Any]) -> None:
    url = entorno["url"]
    # 1. Adjuntar un fichero: lo guarda la interfaz en datos/subidos/.
    estado, cuerpo = _post(f"{url}/api/ficheros?nombre=notas.csv", b"id,nota\n1,7.5\n", "text/csv")
    assert estado == 200 and json.loads(cuerpo)["ruta"] == "subidos/notas.csv"
    assert (entorno["raiz"] / "datos" / "subidos" / "notas.csv").read_text() == "id,nota\n1,7.5\n"
    assert _post(f"{url}/api/ficheros?nombre=notas.csv", b"x", "text/csv")[0] == 409

    # 2. Mensaje con el adjunto: el agente lo recibe y la sesión queda abierta.
    estado, cuerpo = _post(f"{url}/api/mensaje", json.dumps(
        {"texto": "Perfílalo", "adjuntos": ["subidos/notas.csv"]}).encode())
    eventos = _eventos(cuerpo)
    assert estado == 200
    assert eventos[0] == {"tipo": "sesion", "sesion": "ses-1"}
    assert "subidos/notas.csv" in eventos[1]["texto"] and "Perfílalo" in eventos[1]["texto"]
    # Tras el fin del agente llega, en el mismo flujo, la versión de negocio.
    assert eventos[-2]["tipo"] == "fin" and eventos[-2]["aprobaciones"] == []
    assert eventos[-1] == {"tipo": "negocio",
                           "texto": "Te propongo este diseño para el cuadro de mando."}

    # 3. Petición destructiva: Claude Code la deniega y la interfaz pide aprobación.
    _, cuerpo = _post(f"{url}/api/mensaje", json.dumps(
        {"texto": "borra la tabla pruebas, lo confirmo", "sesion": "ses-1"}).encode())
    fin = _eventos(cuerpo)[-2]
    assert fin["aprobaciones"] == [{"plan_id": "plan_abc",
                                    "motivo": "La persona pidió borrar pruebas"}]
    assert entorno["aplicados"] == []  # nada se aplica sin la persona

    # 4. La persona aprueba: la interfaz aplica el plan en el servidor MCP y se lo cuenta
    #    al agente en la misma sesión.
    _, cuerpo = _post(f"{url}/api/aprobar", json.dumps(
        {"sesion": "ses-1", "plan_id": "plan_abc", "motivo": "La persona pidió borrar pruebas",
         "aprobado": True}).encode())
    assert entorno["aplicados"] == [{"plan_id": "plan_abc", "motivo":
                                     "La persona pidió borrar pruebas (aprobado en la interfaz web)"}]
    assert "APROBADO el plan plan_abc" in _eventos(cuerpo)[1]["texto"]

    # 5. Denegar no aplica nada.
    _post(f"{url}/api/aprobar", json.dumps(
        {"sesion": "ses-1", "plan_id": "plan_xyz", "aprobado": False}).encode())
    assert len(entorno["aplicados"]) == 1

    # Cada respuesta del agente va seguida de su reescritura para el modo negocio: una
    # segunda llamada sin herramientas que recibe la petición y el texto técnico.
    todas = [json.loads(x) for x in entorno["llamadas"].read_text(encoding="utf-8").splitlines()]
    reescrituras = [ll for ll in todas if "--system-prompt" in ll["argv"]]
    assert len(reescrituras) == 4
    assert "Perfílalo" in reescrituras[0]["texto"] and "Recibido:" in reescrituras[0]["texto"]
    assert "confirme un borrado" in reescrituras[1]["texto"]
    assert "El usuario ha confirmado la operación." in reescrituras[2]["texto"]
    assert all("--allowedTools" not in ll["argv"] for ll in reescrituras)
    llamadas = [ll for ll in todas if ll not in reescrituras]
    assert len(llamadas) == 4
    assert "--resume" not in llamadas[0]["argv"]
    assert all(ll["argv"][-2:] == ["--resume", "ses-1"] for ll in llamadas[1:])
    assert all(DESTRUCTIVA not in ll["argv"] for ll in llamadas)
    assert "DENEGADO el plan plan_xyz" in llamadas[3]["texto"]


def test_menu_de_cuadros_de_mando(entorno: dict[str, Any]) -> None:
    """La lista del menú «Mis cuadros de mando» sale de ver_dashboards del servidor MCP."""
    with urllib.request.urlopen(f"{entorno['url']}/api/cuadros", timeout=30) as r:
        assert json.loads(r.read()) == {"dashboards": [
            {"id": 7, "nombre": "Hotel · Ocupación", "url": "http://mb.test/dashboard/7"}]}


def test_rechaza_peticiones_de_otras_webs(entorno: dict[str, Any]) -> None:
    cuerpo = json.dumps({"texto": "borra todo"}).encode()
    estado, _ = _post(f"{entorno['url']}/api/mensaje", cuerpo,
                      cabeceras={"Origin": "http://atacante.example"})
    assert estado == 403
    estado, _ = _post(f"{entorno['url']}/api/ficheros?nombre=x.csv", b"a", "text/plain",
                      cabeceras={"Origin": "http://atacante.example"})
    assert estado == 403
    assert not entorno["llamadas"].exists()
