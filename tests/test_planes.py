"""Tests del patrón planificar → aplicar (modelo de plan y almacén)."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from dataops_agent.planes import (
    AlmacenPlanes,
    ErrorPlan,
    EstadoPlan,
    Paso,
    Plan,
    TipoPaso,
    TipoPlan,
)


def _plan(**cambios: object) -> Plan:
    datos: dict[str, object] = {
        "tipo": TipoPlan.CREAR_TABLA,
        "resumen": "Crear tabla clientes",
        "pasos": [Paso(TipoPaso.SQL, "Crear tabla", "CREATE TABLE clientes (id integer)")],
    }
    datos.update(cambios)
    return Plan(**datos)  # type: ignore[arg-type]


@pytest.fixture
def almacen() -> AlmacenPlanes:
    return AlmacenPlanes(timedelta(minutes=60))


def test_plan_expone_sql_e_impacto() -> None:
    datos = _plan(impacto={"objeto_nuevo": "clientes"}).como_dict()
    assert datos["plan_id"].startswith("plan_")
    assert datos["sql"] == "CREATE TABLE clientes (id integer);"
    assert datos["aplicable"] is True
    assert "aplicar_plan(" in datos["siguiente_paso"]


def test_plan_destructivo_indica_herramienta_con_aprobacion() -> None:
    datos = _plan(destructivo=True).como_dict()
    assert "aplicar_plan_destructivo" in datos["siguiente_paso"]


def test_ids_unicos() -> None:
    assert len({_plan().id for _ in range(200)}) == 200


def test_obtener_plan_valido(almacen: AlmacenPlanes) -> None:
    plan = almacen.guardar(_plan())
    assert almacen.obtener_para_aplicar(plan.id) is plan


def test_plan_inexistente(almacen: AlmacenPlanes) -> None:
    with pytest.raises(ErrorPlan, match="No existe"):
        almacen.obtener_para_aplicar("plan_nada")


def test_plan_no_se_aplica_dos_veces(almacen: AlmacenPlanes) -> None:
    plan = almacen.guardar(_plan())
    almacen.marcar(plan.id, EstadoPlan.APLICADO)
    with pytest.raises(ErrorPlan, match="aplicado"):
        almacen.obtener_para_aplicar(plan.id)


def test_plan_caducado(almacen: AlmacenPlanes) -> None:
    plan = almacen.guardar(_plan())
    mas_tarde = datetime.now(UTC) + timedelta(minutes=61)
    with pytest.raises(ErrorPlan, match="caducado"):
        almacen.obtener_para_aplicar(plan.id, ahora=mas_tarde)


def test_plan_alterado_tras_revisarlo(almacen: AlmacenPlanes) -> None:
    plan = almacen.guardar(_plan())
    # Alguien cambia el SQL después de que la persona lo revisara:
    plan.pasos[0] = replace(plan.pasos[0], sql="DROP TABLE clientes")
    with pytest.raises(ErrorPlan, match="alterado"):
        almacen.obtener_para_aplicar(plan.id)


def test_plan_con_bloqueos(almacen: AlmacenPlanes) -> None:
    plan = almacen.guardar(_plan(bloqueos=["3 huérfanos"]))
    assert plan.como_dict()["aplicable"] is False
    with pytest.raises(ErrorPlan, match="huérfanos"):
        almacen.obtener_para_aplicar(plan.id)


def test_pendientes(almacen: AlmacenPlanes) -> None:
    a, b = almacen.guardar(_plan()), almacen.guardar(_plan())
    almacen.marcar(a.id, EstadoPlan.APLICADO)
    assert almacen.pendientes() == [b]


def test_descartar_plan(almacen: AlmacenPlanes) -> None:
    plan = almacen.guardar(_plan())
    assert almacen.descartar(plan.id).estado is EstadoPlan.DESCARTADO
    assert plan not in almacen.pendientes()
    with pytest.raises(ErrorPlan, match="descartado"):
        almacen.obtener_para_aplicar(plan.id)
    with pytest.raises(ErrorPlan):
        almacen.descartar(plan.id)
    assert almacen.obtener(plan.id) is plan
    with pytest.raises(ErrorPlan, match="No existe"):
        almacen.obtener("plan_inexistente")


# ------------------------------------------------- borrado de un dashboard (plan de BI)
class _BIFalso:
    def __init__(self) -> None:
        self.borrados: list[int] = []

    def borrar_dashboard(self, dashboard_id: int) -> None:
        self.borrados.append(dashboard_id)


_DASHBOARD = {"id": 7, "nombre": "Ventas", "url": "http://mb/dashboard/7",
              "elementos": [{"seccion": "Resumen"}, {"pregunta_id": 1}, {"pregunta_id": 2}]}


def test_plan_borrado_dashboard_es_destructivo() -> None:
    from dataops_agent.planes import plan_borrado_dashboard

    datos = plan_borrado_dashboard(_DASHBOARD).como_dict()
    assert datos["destructivo"] is True and datos["tipo"] == "borrado_dashboard"
    assert datos["sql"] == ""  # no es SQL: lo describen los pasos
    assert "Ventas" in datos["pasos"][0]
    assert datos["impacto"]["preguntas_en_el_dashboard"] == 2
    assert "aplicar_plan_destructivo" in datos["siguiente_paso"]


def test_borrado_dashboard_solo_con_aprobacion(almacen: AlmacenPlanes) -> None:
    pytest.importorskip("psycopg")
    from dataops_agent.aplicador import Aplicador, RequiereConfirmacion
    from dataops_agent.config import Config
    from dataops_agent.planes import plan_borrado_dashboard

    bi = _BIFalso()
    # Un plan de BI no usa PostgreSQL: no hacen falta conexión ni validador.
    aplicador = Aplicador(Config(), None, None, almacen, bi)  # type: ignore[arg-type]
    plan = almacen.guardar(plan_borrado_dashboard(_DASHBOARD))
    with pytest.raises(RequiereConfirmacion):
        aplicador.aplicar(plan.id, permitir_destructivo=False)
    assert bi.borrados == []
    resultado = aplicador.aplicar(plan.id, permitir_destructivo=True)
    assert resultado["estado"] == "aplicado" and bi.borrados == [7]
    assert almacen.obtener(plan.id).estado is EstadoPlan.APLICADO
    with pytest.raises(ErrorPlan):  # un plan solo se aplica una vez
        aplicador.aplicar(plan.id, permitir_destructivo=True)
