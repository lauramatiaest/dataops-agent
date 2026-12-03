"""Datos de dominios distintos de las ventas: reproducibles, íntegros y con manifiesto fiel."""

from __future__ import annotations

import csv
import json
from decimal import Decimal
from pathlib import Path

import pytest

from datos import generar_otros_dominios as gen


def _leer(ruta: Path) -> list[dict[str, str]]:
    with ruta.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def test_misma_semilla_mismos_ficheros(tmp_path: Path) -> None:
    gen.main(["--salida", str(tmp_path / "a")])
    gen.main(["--salida", str(tmp_path / "b")])
    for fichero in sorted((tmp_path / "a").rglob("*.*")):
        gemelo = tmp_path / "b" / fichero.relative_to(tmp_path / "a")
        assert fichero.read_bytes() == gemelo.read_bytes(), fichero.name


def test_academico_integro_y_cuadra_con_el_manifiesto(tmp_path: Path) -> None:
    gen.main(["--salida", str(tmp_path)])
    carpeta = tmp_path / "academico"
    asignaturas = {f["codigo"] for f in _leer(carpeta / "asignaturas.csv")}
    alumnos = {f["alumno_id"] for f in _leer(carpeta / "alumnos.csv")}
    matriculas = _leer(carpeta / "matriculas.csv")
    manifiesto = json.loads((carpeta / "manifiesto.json").read_text(encoding="utf-8"))

    assert {f["alumno_id"] for f in matriculas} <= alumnos
    assert {f["codigo_asignatura"] for f in matriculas} <= asignaturas
    assert len({f["matricula_id"] for f in matriculas}) == len(matriculas)
    assert manifiesto["filas"]["matriculas"] == len(matriculas)
    # La nota vacía corresponde exactamente a "no presentado"; el aprobado empieza en 5.
    for f in matriculas:
        assert (f["nota"] == "") == (f["estado"] == "no_presentado")
        if f["nota"]:
            assert (Decimal(f["nota"]) >= 5) == (f["estado"] == "aprobado")
    suma = sum(Decimal(f["nota"]) for f in matriculas if f["nota"])
    assert str(suma) == manifiesto["suma_notas"]


def test_energia_integra_y_cuadra_con_el_manifiesto(tmp_path: Path) -> None:
    gen.main(["--salida", str(tmp_path)])
    carpeta = tmp_path / "energia"
    edificios = {f["edificio_id"] for f in _leer(carpeta / "edificios.csv")}
    lecturas = _leer(carpeta / "lecturas_diarias.csv")
    manifiesto = json.loads((carpeta / "manifiesto.json").read_text(encoding="utf-8"))

    assert {f["edificio_id"] for f in lecturas} == edificios
    assert len(lecturas) == len(edificios) * gen.DIAS_ENERGIA
    # Una lectura por edificio y día.
    assert len({(f["edificio_id"], f["fecha"]) for f in lecturas}) == len(lecturas)
    sin_dato = sum(f["kwh"] == "" for f in lecturas)
    assert sin_dato == manifiesto["lecturas_sin_dato"] > 0
    assert str(sum(Decimal(f["kwh"]) for f in lecturas if f["kwh"])) == manifiesto["suma_kwh"]


@pytest.fixture(scope="module")
def generados(tmp_path_factory: pytest.TempPathFactory) -> Path:
    salida = tmp_path_factory.mktemp("dominios")
    gen.main(["--salida", str(salida)])
    return salida


@pytest.mark.parametrize("dominio", sorted(gen.DOMINIOS))
def test_cada_dominio_cuadra_con_su_manifiesto(generados: Path, dominio: str) -> None:
    """Recuentos del manifiesto, identificadores únicos y relaciones declaradas."""
    carpeta = generados / dominio
    manifiesto = json.loads((carpeta / "manifiesto.json").read_text(encoding="utf-8"))
    tablas = {t: _leer(carpeta / f"{t}.csv") for t in manifiesto["filas"]}
    for tabla, filas in tablas.items():
        assert len(filas) == manifiesto["filas"][tabla] > 0
        identificador = next(iter(filas[0]))  # la primera columna es la clave
        assert len({f[identificador] for f in filas}) == len(filas), tabla
    for relacion in manifiesto["relaciones"]:
        origen, destino = (lado.strip().split(".") for lado in relacion.split("->"))
        hijos = {f[origen[1]] for f in tablas[origen[0]] if f[origen[1]] != ""}
        padres = {f[destino[1]] for f in tablas[destino[0]]}
        assert hijos <= padres, relacion
