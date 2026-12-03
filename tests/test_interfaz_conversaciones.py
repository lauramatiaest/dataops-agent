"""Interfaz web: conversaciones guardadas para reabrirlas y continuarlas."""

from __future__ import annotations

import json
import socket
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest
import uvicorn

from interfaz import servidor as interfaz

PERSONA = {"rol": "persona", "texto": "Carga los ficheros de datos/energia", "adjuntos": []}
AGENTE = {"rol": "agente", "partes": [{"tipo": "texto", "texto": "Hecho."}], "enCurso": False}


def test_guardar_listar_y_leer(tmp_path: Path) -> None:
    guardada = interfaz.guardar_conversacion(
        tmp_path, {"id": "ses-1", "sesion": "ses-1", "mensajes": [PERSONA, AGENTE]})
    assert guardada["titulo"] == "Carga los ficheros de datos/energia"
    # Guardar de nuevo la misma conversación la sustituye (no la duplica).
    interfaz.guardar_conversacion(
        tmp_path, {"id": "ses-1", "sesion": "ses-2", "mensajes": [PERSONA, AGENTE, PERSONA]})
    solo_adjuntos = {"rol": "persona", "texto": "", "adjuntos": ["subidos/a.csv"]}
    interfaz.guardar_conversacion(
        tmp_path, {"id": "ses-9", "sesion": "ses-9", "mensajes": [solo_adjuntos]})

    lista = interfaz.listar_conversaciones(tmp_path)
    assert sorted(c["id"] for c in lista) == ["ses-1", "ses-9"]
    assert {c["id"]: c["mensajes"] for c in lista}["ses-1"] == 3
    assert {c["id"]: c["titulo"] for c in lista}["ses-9"] == "subidos/a.csv"
    leida = interfaz.leer_conversacion(tmp_path, "ses-1")
    assert leida["sesion"] == "ses-2" and leida["mensajes"][1] == AGENTE


@pytest.mark.parametrize("datos", [
    {"id": "../fuera", "sesion": "s", "mensajes": [PERSONA]},
    {"id": "ok", "sesion": "s/../x", "mensajes": [PERSONA]},
    {"id": "ok", "sesion": "s", "mensajes": []},
    {"id": "ok", "sesion": "s", "mensajes": "no es una lista"},
])
def test_rechaza_conversaciones_no_validas(tmp_path: Path, datos: dict) -> None:
    with pytest.raises(ValueError):
        interfaz.guardar_conversacion(tmp_path, datos)
    assert not list(tmp_path.iterdir())


def test_leer_no_sale_del_directorio(tmp_path: Path) -> None:
    (tmp_path / "secreto.json").write_text("{}", encoding="utf-8")
    carpeta = tmp_path / "conversaciones"
    assert interfaz.leer_conversacion(carpeta, "../secreto") is None
    assert interfaz.leer_conversacion(carpeta, "no-existe") is None
    assert interfaz.listar_conversaciones(carpeta) == []


def test_api_de_conversaciones(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        puerto = int(s.getsockname()[1])
    monkeypatch.setenv("DATAOPS_INTERFAZ_PUERTO", str(puerto))
    monkeypatch.setenv("DATAOPS_MCP_TOKEN", "t" * 32)
    http = uvicorn.Server(uvicorn.Config(interfaz.crear_app(interfaz.Ajustes(tmp_path)),
                                         host="127.0.0.1", port=puerto, log_level="warning"))
    threading.Thread(target=http.run, daemon=True).start()
    for _ in range(50):
        if http.started:
            break
        time.sleep(0.1)
    url = f"http://127.0.0.1:{puerto}/api/conversaciones"
    try:
        cuerpo = json.dumps({"id": "ses-1", "sesion": "ses-1", "mensajes": [PERSONA]}).encode()
        peticion = urllib.request.Request(url, data=cuerpo, method="POST",
                                          headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(peticion, timeout=10) as r:
            assert json.loads(r.read())["id"] == "ses-1"
        with urllib.request.urlopen(url, timeout=10) as r:
            assert [c["id"] for c in json.loads(r.read())] == ["ses-1"]
        with urllib.request.urlopen(f"{url}/ses-1", timeout=10) as r:
            assert json.loads(r.read())["mensajes"] == [PERSONA]
        assert (tmp_path / "conversaciones" / "ses-1.json").is_file()
    finally:
        http.should_exit = True


def test_borrar_conversacion(tmp_path: Path) -> None:
    interfaz.guardar_conversacion(tmp_path, {"id": "ses-1", "sesion": "ses-1",
                                             "mensajes": [PERSONA]})
    assert not interfaz.borrar_conversacion(tmp_path, "../ses-1")
    assert interfaz.borrar_conversacion(tmp_path, "ses-1")
    assert not interfaz.borrar_conversacion(tmp_path, "ses-1")  # ya no existe
    assert interfaz.listar_conversaciones(tmp_path) == []


def test_listar_datos(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "energia").mkdir()
    (tmp_path / "energia" / "edificios.csv").write_bytes(b"id\n1\n")
    (tmp_path / "energia" / "manifiesto.json").write_text("{}", encoding="utf-8")
    (tmp_path / "energia" / "notas.txt").write_text("x", encoding="utf-8")
    (tmp_path / "grande.json").write_text("[" + "1," * 20 + "1]", encoding="utf-8")
    monkeypatch.setattr(interfaz, "TAMANO_MAXIMO", 20)
    assert interfaz.listar_datos(tmp_path) == [
        {"carpeta": "energia", "ficheros": [{"ruta": "energia/edificios.csv",
                                             "nombre": "edificios.csv", "bytes": 5,
                                             "admitido": True}]},
        {"carpeta": ".", "ficheros": [{"ruta": "grande.json", "nombre": "grande.json",
                                       "bytes": 43, "admitido": False}]},
    ]
    assert interfaz.listar_datos(tmp_path / "no-existe") == []


@pytest.mark.parametrize("ruta", ["../.env.csv", "/etc/x.csv", "academico/x.py",
                                  "a/../../b.csv"])
def test_rutas_de_datos_no_validas(ruta: str) -> None:
    assert not interfaz.RUTA_DATOS_VALIDA.match(ruta)


def test_api_de_datos_y_borrado(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "datos" / "hotel").mkdir(parents=True)
    (tmp_path / "datos" / "hotel" / "reservas.csv").write_text("id\n1\n", encoding="utf-8")
    interfaz.guardar_conversacion(tmp_path / "conversaciones",
                                  {"id": "ses-1", "sesion": "ses-1", "mensajes": [PERSONA]})
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        puerto = int(s.getsockname()[1])
    monkeypatch.setenv("DATAOPS_INTERFAZ_PUERTO", str(puerto))
    monkeypatch.setenv("DATAOPS_MCP_TOKEN", "t" * 32)
    http = uvicorn.Server(uvicorn.Config(interfaz.crear_app(interfaz.Ajustes(tmp_path)),
                                         host="127.0.0.1", port=puerto, log_level="warning"))
    threading.Thread(target=http.run, daemon=True).start()
    for _ in range(50):
        if http.started:
            break
        time.sleep(0.1)
    url = f"http://127.0.0.1:{puerto}/api"
    try:
        with urllib.request.urlopen(f"{url}/ficheros", timeout=10) as r:
            datos = json.loads(r.read())
        assert datos["limite_mb"] == 200
        assert datos["carpetas"][0]["ficheros"][0]["ruta"] == "hotel/reservas.csv"
        # Un mensaje con una ruta fuera de datos/ se rechaza sin llegar al agente.
        cuerpo = json.dumps({"texto": "x", "adjuntos": ["../.env.csv"]}).encode()
        peticion = urllib.request.Request(f"{url}/mensaje", data=cuerpo, method="POST",
                                          headers={"Content-Type": "application/json"})
        with pytest.raises(urllib.error.HTTPError) as error:
            urllib.request.urlopen(peticion, timeout=10)
        assert error.value.code == 400
        borrar = urllib.request.Request(f"{url}/conversaciones/ses-1", method="DELETE")
        with urllib.request.urlopen(borrar, timeout=10) as r:
            assert json.loads(r.read()) == {"borrada": "ses-1"}
        assert not (tmp_path / "conversaciones" / "ses-1.json").exists()
        # El frontend se sirve como módulos de JavaScript (si no, el navegador no lo ejecuta).
        raiz_web = f"http://127.0.0.1:{puerto}/web"
        for ruta in ("js/main.js", "js/componentes/Mensaje.js", "vendor/librerias.min.js"):
            with urllib.request.urlopen(f"{raiz_web}/{ruta}", timeout=10) as r:
                assert r.headers["content-type"].startswith("text/javascript"), ruta
    finally:
        http.should_exit = True
