"""Generador de datos sintéticos de dominios distintos de las ventas (semilla fija).

Sirve para comprobar que el agente no depende del ejemplo de comercio electrónico:
las skills, las barreras y el flujo planificar→aplicar son los mismos, pero los datos
tienen otra estructura y otras preguntas de negocio.

Produce nueve conjuntos, cada uno en su carpeta de ``datos/`` (con las ventas de
``generar_datos.py`` son diez dominios). Los dos primeros se describen aquí; los demás,
en su sección: ``rrhh`` (departamentos, empleados y ausencias), ``incidencias`` (soporte
informático con SLA), ``logistica`` (envíos), ``hotel`` (reservas), ``biblioteca``
(préstamos), ``calidad_aire`` (mediciones diarias) y ``marketing`` (campañas y leads).

* ``datos/academico/``: asignaturas.csv, alumnos.csv y matriculas.csv. Rendimiento
  académico de un grado: notas por asignatura y convocatoria. Las matrículas de
  alumnos que no se presentan tienen la nota vacía (estado ``no_presentado``).
* ``datos/energia/``: edificios.csv y lecturas_diarias.csv. Consumo eléctrico diario de
  un campus durante un año (octubre de 2025 a septiembre de 2026), con estacionalidad
  y menos consumo en fin de semana. Algunas lecturas llegan sin dato (sensor caído):
  ``kwh`` vacío.

Como en ``generar_datos.py``, todos los valores salen de ``random.Random(semilla)`` y
cada conjunto incluye ``manifiesto.json`` con recuentos y sumas de control, que es la
"verdad" contra la que se comprueban las respuestas del agente. No usa Faker: los
nombres salen de listas fijas.

Uso:  python datos/generar_otros_dominios.py [--semilla 42] [--salida datos]
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
from collections import Counter
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

Filas = list[dict[str, Any]]

# ------------------------------------------------------------------ académico
ASIGNATURAS = [  # (nombre, curso, área)
    ("Fundamentos de programación", 1, "Programación"),
    ("Cálculo", 1, "Matemáticas"),
    ("Álgebra", 1, "Matemáticas"),
    ("Estructura de computadores", 1, "Sistemas"),
    ("Programación orientada a objetos", 1, "Programación"),
    ("Estadística", 1, "Matemáticas"),
    ("Estructuras de datos", 2, "Programación"),
    ("Bases de datos", 2, "Datos"),
    ("Sistemas operativos", 2, "Sistemas"),
    ("Redes de computadores", 2, "Sistemas"),
    ("Matemática discreta", 2, "Matemáticas"),
    ("Ingeniería del software", 2, "Gestión"),
    ("Algoritmia", 3, "Programación"),
    ("Inteligencia artificial", 3, "Datos"),
    ("Sistemas distribuidos", 3, "Sistemas"),
    ("Gestión de proyectos", 3, "Gestión"),
    ("Minería de datos", 3, "Datos"),
    ("Seguridad informática", 3, "Sistemas"),
    ("Aprendizaje automático", 4, "Datos"),
    ("Computación en la nube", 4, "Sistemas"),
    ("Arquitectura del software", 4, "Programación"),
    ("Visualización de datos", 4, "Datos"),
    ("Dirección de empresas", 4, "Gestión"),
    ("Ética y legislación", 4, "Gestión"),
]
# Dificultad por área: desplaza la nota media (más negativo = más difícil).
DIFICULTAD = {"Matemáticas": -1.2, "Programación": -0.4, "Sistemas": -0.6,
              "Datos": 0.0, "Gestión": 0.8}
TITULACIONES = ["Ingeniería Informática", "Ciencia de Datos"]
N_ALUMNOS = 300
CURSO_ACADEMICO = "2025-26"


def generar_academico(semilla: int) -> dict[str, Filas]:
    rnd = random.Random(semilla)
    asignaturas = [
        {"codigo": f"ASG-{curso}{i:02d}", "nombre": nombre, "curso": curso,
         "creditos": 6, "area": area}
        for i, (nombre, curso, area) in enumerate(ASIGNATURAS, start=1)
    ]
    alumnos: Filas = []
    for alumno_id in range(1, N_ALUMNOS + 1):
        anio = rnd.choice([2022, 2023, 2023, 2024, 2024, 2025, 2025, 2025])
        alumnos.append({
            "alumno_id": alumno_id,
            "titulacion": rnd.choices(TITULACIONES, weights=[65, 35])[0],
            "anio_ingreso": anio,
            "modalidad": rnd.choices(["presencial", "online"], weights=[70, 30])[0],
        })

    matriculas: Filas = []
    for alumno in alumnos:
        curso_max = min(4, 2026 - alumno["anio_ingreso"])  # 2025 → 1.º, 2022 → 4.º
        capacidad = rnd.gauss(0, 1.3)  # rendimiento propio del alumno
        online = alumno["modalidad"] == "online"
        disponibles = [a for a in asignaturas if a["curso"] in (curso_max, curso_max - 1)]
        elegidas = rnd.sample(disponibles, k=min(len(disponibles), rnd.randint(5, 9)))
        for asig in elegidas:
            for convocatoria in ("ordinaria", "extraordinaria"):
                if rnd.random() < (0.12 if online else 0.07):
                    nota, estado = "", "no_presentado"
                else:
                    media = 6.0 + capacidad + DIFICULTAD[asig["area"]] - (0.3 if online else 0)
                    valor = min(10.0, max(0.0, rnd.gauss(media, 1.6)))
                    nota = float(Decimal(str(valor)).quantize(Decimal("0.1"), ROUND_HALF_UP))
                    estado = "aprobado" if nota >= 5 else "suspenso"
                matriculas.append({
                    "matricula_id": len(matriculas) + 1,
                    "alumno_id": alumno["alumno_id"],
                    "codigo_asignatura": asig["codigo"],
                    "curso_academico": CURSO_ACADEMICO,
                    "convocatoria": convocatoria,
                    "nota": nota,
                    "estado": estado,
                })
                if estado == "aprobado":
                    break  # quien aprueba en la ordinaria no va a la extraordinaria
    return {"asignaturas": asignaturas, "alumnos": alumnos, "matriculas": matriculas}


def manifiesto_academico(c: dict[str, Filas], semilla: int) -> dict[str, Any]:
    m = c["matriculas"]
    notas = [Decimal(str(f["nota"])) for f in m if f["nota"] != ""]
    por_estado = Counter(f["estado"] for f in m)
    aprobados_por_area: Counter[str] = Counter()
    presentados_por_area: Counter[str] = Counter()
    area = {a["codigo"]: a["area"] for a in c["asignaturas"]}
    for f in m:
        if f["estado"] != "no_presentado":
            presentados_por_area[area[f["codigo_asignatura"]]] += 1
            aprobados_por_area[area[f["codigo_asignatura"]]] += f["estado"] == "aprobado"
    return {
        "semilla": semilla,
        "descripcion": "Rendimiento académico de un grado (curso 2025-26). Una matrícula "
                       "es un alumno en una asignatura y convocatoria.",
        "filas": {k: len(v) for k, v in c.items()},
        "matriculas_por_estado": dict(sorted(por_estado.items())),
        "matriculas_por_convocatoria": dict(sorted(Counter(f["convocatoria"] for f in m).items())),
        "suma_notas": str(sum(notas)),
        "nota_media_presentados": str((sum(notas) / len(notas)).quantize(
            Decimal("0.01"), ROUND_HALF_UP)),
        "tasa_aprobados_por_area_pct": {
            a: str((Decimal(100) * aprobados_por_area[a] / presentados_por_area[a]).quantize(
                Decimal("0.01"), ROUND_HALF_UP))
            for a in sorted(presentados_por_area)
        },
        "relaciones": ["matriculas.alumno_id -> alumnos.alumno_id",
                       "matriculas.codigo_asignatura -> asignaturas.codigo"],
    }


# -------------------------------------------------------------------- energía
EDIFICIOS = [  # (nombre, uso, superficie m2, consumo base kWh/día)
    ("Aulario A", "docente", 6200, 1450), ("Aulario B", "docente", 5400, 1250),
    ("Laboratorios", "docente", 3900, 1900), ("Biblioteca", "docente", 4100, 980),
    ("Rectorado", "oficinas", 2800, 720), ("Edificio de servicios", "oficinas", 2300, 610),
    ("Centro de datos", "tecnico", 900, 2600), ("Polideportivo", "deportivo", 3500, 830),
    ("Residencia Norte", "residencial", 4800, 1120), ("Residencia Sur", "residencial",
                                                        4300, 1010),
    ("Cafetería", "servicios", 1200, 540), ("Aparcamiento", "servicios", 7000, 260),
]
INICIO_ENERGIA = date(2025, 10, 1)
DIAS_ENERGIA = 365
PROB_SIN_DATO = 0.015


def generar_energia(semilla: int) -> dict[str, Filas]:
    rnd = random.Random(semilla)
    edificios = [
        {"edificio_id": f"ED-{i:02d}", "nombre": nombre, "uso": uso, "superficie_m2": sup}
        for i, (nombre, uso, sup, _base) in enumerate(EDIFICIOS, start=1)
    ]
    lecturas: Filas = []
    for dia in range(DIAS_ENERGIA):
        fecha = INICIO_ENERGIA + timedelta(days=dia)
        # Temperatura media de Madrid aproximada: mínimo a mediados de enero.
        temp = 15 + 10 * math.sin(2 * math.pi * (fecha.timetuple().tm_yday - 105) / 365)
        temp += rnd.gauss(0, 2)
        clima = 1 + 0.025 * abs(temp - 18)  # calefacción o refrigeración
        agosto = fecha.month == 8
        finde = fecha.weekday() >= 5
        for edif, (_n, uso, _s, base) in zip(edificios, EDIFICIOS, strict=True):
            factor = clima
            if uso in ("docente", "oficinas", "servicios"):
                factor *= 0.35 if finde else 1.0
                factor *= 0.3 if agosto else 1.0
            elif uso == "residencial":
                factor *= 0.5 if agosto else 1.0
            elif uso == "deportivo":
                factor *= 1.15 if finde else 1.0
            kwh: Any = ""
            if rnd.random() >= PROB_SIN_DATO:
                valor = base * factor * rnd.uniform(0.92, 1.08)
                kwh = float(Decimal(str(valor)).quantize(Decimal("0.01"), ROUND_HALF_UP))
            lecturas.append({
                "lectura_id": len(lecturas) + 1,
                "edificio_id": edif["edificio_id"],
                "fecha": fecha.isoformat(),
                "kwh": kwh,
                "temperatura_media": float(Decimal(str(temp)).quantize(
                    Decimal("0.1"), ROUND_HALF_UP)),
            })
    return {"edificios": edificios, "lecturas_diarias": lecturas}


def manifiesto_energia(c: dict[str, Filas], semilla: int) -> dict[str, Any]:
    lect = c["lecturas_diarias"]
    con_dato = [Decimal(str(f["kwh"])) for f in lect if f["kwh"] != ""]
    uso = {e["edificio_id"]: e["uso"] for e in c["edificios"]}
    por_uso: dict[str, Decimal] = {}
    for f in lect:
        if f["kwh"] != "":
            por_uso[uso[f["edificio_id"]]] = (
                por_uso.get(uso[f["edificio_id"]], Decimal(0)) + Decimal(str(f["kwh"])))
    return {
        "semilla": semilla,
        "descripcion": "Consumo eléctrico diario por edificio de un campus "
                       f"({INICIO_ENERGIA.isoformat()} a "
                       f"{(INICIO_ENERGIA + timedelta(days=DIAS_ENERGIA - 1)).isoformat()}).",
        "filas": {k: len(v) for k, v in c.items()},
        "lecturas_sin_dato": len(lect) - len(con_dato),
        "suma_kwh": str(sum(con_dato)),
        "kwh_por_uso": {k: str(v) for k, v in sorted(por_uso.items())},
        "relaciones": ["lecturas_diarias.edificio_id -> edificios.edificio_id"],
    }


# ============================================================ dominios adicionales
# Siete dominios más, con estructuras distintas entre sí (series diarias, fechas y
# horas, valores vacíos con significado, reglas de negocio propias). Cada uno usa su
# propia semilla derivada para que añadir un dominio no cambie los demás.

def _d(valor: float, paso: str = "0.01") -> float:
    """Redondeo comercial (no el del banquero) a ``paso``."""
    return float(Decimal(str(valor)).quantize(Decimal(paso), ROUND_HALF_UP))


def _suma(filas: Filas, columna: str) -> str:
    return str(sum(Decimal(str(f[columna])) for f in filas if f[columna] != ""))


def _cuenta(filas: Filas, columna: str) -> dict[str, int]:
    return dict(sorted(Counter(str(f[columna]) for f in filas).items()))


def _fecha(rnd: random.Random, inicio: date, fin: date) -> date:
    return inicio + timedelta(days=rnd.randint(0, (fin - inicio).days))


def _base(descripcion: str, c: dict[str, Filas], semilla: int,
          relaciones: list[str]) -> dict[str, Any]:
    return {"semilla": semilla, "descripcion": descripcion,
            "filas": {k: len(v) for k, v in c.items()}, "relaciones": relaciones}


# ---------------------------------------------------------------- recursos humanos
DEPARTAMENTOS = [("Dirección", "Madrid"), ("Finanzas", "Madrid"),
                 ("Recursos Humanos", "Madrid"), ("Tecnología", "Valencia"),
                 ("Ventas", "Barcelona"), ("Marketing", "Barcelona"),
                 ("Operaciones", "Sevilla"), ("Atención al cliente", "Sevilla")]
SALARIO_BASE = {"administrativo": 24000, "tecnico": 31000, "analista": 38000,
                "responsable": 52000}
DIAS_AUSENCIA = {"vacaciones": (1, 10), "enfermedad": (1, 15),
                 "asuntos_propios": (1, 2), "formacion": (1, 3)}


def generar_rrhh(semilla: int) -> dict[str, Filas]:
    rnd = random.Random(semilla + 101)
    departamentos = [{"departamento_id": f"D{i:02d}", "nombre": n, "sede": sede}
                     for i, (n, sede) in enumerate(DEPARTAMENTOS, start=1)]
    empleados: Filas = []
    for empleado_id in range(1001, 1241):
        categoria = rnd.choices(list(SALARIO_BASE), weights=[25, 35, 28, 12])[0]
        parcial = rnd.random() < 0.15
        empleados.append({
            "empleado_id": empleado_id,
            "departamento_id": rnd.choices(departamentos, weights=[3, 8, 5, 25, 22, 10,
                                                                   15, 12])[0]["departamento_id"],
            "categoria": categoria,
            "fecha_alta": _fecha(rnd, date(2012, 1, 1), date(2026, 6, 30)).isoformat(),
            "jornada": "parcial" if parcial else "completa",
            "salario_anual": _d(SALARIO_BASE[categoria] * rnd.uniform(0.9, 1.25)
                                * (0.6 if parcial else 1)),
        })
    ausencias: Filas = []
    for emp in empleados:
        for _ in range(rnd.randint(0, 7)):
            tipo = rnd.choices(list(DIAS_AUSENCIA), weights=[55, 20, 15, 10])[0]
            ausencias.append({
                "ausencia_id": len(ausencias) + 1, "empleado_id": emp["empleado_id"],
                "tipo": tipo,
                "fecha_inicio": _fecha(rnd, date(2025, 1, 1), date(2026, 9, 30)).isoformat(),
                "dias": rnd.randint(*DIAS_AUSENCIA[tipo]),
            })
    return {"departamentos": departamentos, "empleados": empleados, "ausencias": ausencias}


def manifiesto_rrhh(c: dict[str, Filas], semilla: int) -> dict[str, Any]:
    dias: Counter[str] = Counter()
    for a in c["ausencias"]:
        dias[a["tipo"]] += a["dias"]
    return {**_base("Plantilla de una empresa: departamentos, empleados y ausencias "
                    "(enero de 2025 a septiembre de 2026). Salario anual bruto en euros.",
                    c, semilla, ["empleados.departamento_id -> departamentos.departamento_id",
                                 "ausencias.empleado_id -> empleados.empleado_id"]),
            "empleados_por_departamento": _cuenta(c["empleados"], "departamento_id"),
            "empleados_por_jornada": _cuenta(c["empleados"], "jornada"),
            "suma_salario_anual": _suma(c["empleados"], "salario_anual"),
            "dias_de_ausencia_por_tipo": dict(sorted(dias.items()))}


# ------------------------------------------------------- incidencias de soporte IT
SLA_HORAS = {"critica": 4, "alta": 8, "media": 24, "baja": 72}
MEDIA_RESOLUCION = {"critica": 3.0, "alta": 6.0, "media": 18.0, "baja": 48.0}


def generar_incidencias(semilla: int) -> dict[str, Filas]:
    rnd = random.Random(semilla + 202)
    niveles = ["N1"] * 8 + ["N2"] * 5 + ["N3"] * 2
    tecnicos = [{"tecnico_id": f"T{i:02d}", "nivel": nivel,
                 "turno": "mañana" if i % 2 else "tarde"}
                for i, nivel in enumerate(niveles, start=1)]
    incidencias: Filas = []
    for incidencia_id in range(1, 2001):
        prioridad = rnd.choices(list(SLA_HORAS), weights=[5, 20, 40, 35])[0]
        abierta = datetime.combine(_fecha(rnd, date(2026, 1, 1), date(2026, 9, 30)),
                                   datetime.min.time()) + timedelta(
            hours=rnd.randint(7, 20), minutes=rnd.choice([0, 15, 30, 45]))
        sin_cerrar = abierta.date() > date(2026, 9, 20) and rnd.random() < 0.5
        horas = max(0.25, rnd.gauss(MEDIA_RESOLUCION[prioridad],
                                    MEDIA_RESOLUCION[prioridad] * 0.6))
        incidencias.append({
            "incidencia_id": incidencia_id,
            "tecnico_id": rnd.choice(tecnicos)["tecnico_id"],
            "categoria": rnd.choices(["red", "hardware", "software", "accesos", "correo"],
                                     weights=[15, 20, 35, 20, 10])[0],
            "prioridad": prioridad,
            "abierta": abierta.strftime("%Y-%m-%d %H:%M"),
            "cerrada": "" if sin_cerrar else
            (abierta + timedelta(minutes=round(horas * 60))).strftime("%Y-%m-%d %H:%M"),
            "estado": "abierta" if sin_cerrar else "cerrada",
        })
    return {"tecnicos": tecnicos, "incidencias": incidencias}


def manifiesto_incidencias(c: dict[str, Filas], semilla: int) -> dict[str, Any]:
    formato = "%Y-%m-%d %H:%M"
    fuera: Counter[str] = Counter()
    for f in c["incidencias"]:
        if f["cerrada"]:
            horas = (datetime.strptime(f["cerrada"], formato)
                     - datetime.strptime(f["abierta"], formato)).total_seconds() / 3600
            fuera[f["prioridad"]] += horas > SLA_HORAS[f["prioridad"]]
    return {**_base("Incidencias de un servicio de soporte informático (enero a septiembre "
                    "de 2026). Las abiertas no tienen fecha de cierre.", c, semilla,
                    ["incidencias.tecnico_id -> tecnicos.tecnico_id"]),
            "regla_sla_horas": SLA_HORAS,
            "incidencias_por_estado": _cuenta(c["incidencias"], "estado"),
            "incidencias_por_prioridad": _cuenta(c["incidencias"], "prioridad"),
            "cerradas_fuera_de_sla_por_prioridad": dict(sorted(fuera.items()))}


# ------------------------------------------------------------------ logística
ALMACENES = ["Madrid", "Barcelona", "Valencia", "Sevilla", "Zaragoza"]
PROVINCIAS = ["Madrid", "Barcelona", "Valencia", "Sevilla", "Zaragoza", "Málaga",
              "Murcia", "Alicante", "Bizkaia", "A Coruña", "Asturias", "Granada",
              "Toledo", "Navarra", "Baleares"]


def generar_logistica(semilla: int) -> dict[str, Filas]:
    rnd = random.Random(semilla + 303)
    almacenes = [{"almacen_id": f"ALM-{i}", "ciudad": ciudad}
                 for i, ciudad in enumerate(ALMACENES, start=1)]
    envios: Filas = []
    for envio_id in range(1, 3001):
        almacen = rnd.choices(almacenes, weights=[35, 25, 18, 12, 10])[0]
        destino = rnd.choice(PROVINCIAS)
        plazo = 1 if destino == almacen["ciudad"] else rnd.choice([2, 2, 3])
        enviado = _fecha(rnd, date(2026, 1, 2), date(2026, 9, 25))
        estado = rnd.choices(["entregado", "devuelto", "extraviado"], weights=[94, 5, 1])[0]
        dias = max(1, plazo + round(rnd.gauss(0.2, 1.1)))
        peso = _d(rnd.uniform(0.2, 30))
        envios.append({
            "envio_id": envio_id, "almacen_id": almacen["almacen_id"],
            "provincia_destino": destino, "fecha_envio": enviado.isoformat(),
            "plazo_prometido_dias": plazo,
            "fecha_entrega": (enviado + timedelta(days=dias)).isoformat()
            if estado == "entregado" else "",
            "peso_kg": peso, "coste_eur": _d(3.5 + peso * 0.42 + rnd.uniform(0, 2)),
            "estado": estado,
        })
    return {"almacenes": almacenes, "envios": envios}


def manifiesto_logistica(c: dict[str, Filas], semilla: int) -> dict[str, Any]:
    a_tiempo = sum(
        1 for f in c["envios"] if f["fecha_entrega"] and
        (date.fromisoformat(f["fecha_entrega"]) - date.fromisoformat(f["fecha_envio"])).days
        <= f["plazo_prometido_dias"])
    return {**_base("Envíos de paquetería desde cinco almacenes (enero a septiembre de "
                    "2026). Solo los entregados tienen fecha de entrega.", c, semilla,
                    ["envios.almacen_id -> almacenes.almacen_id"]),
            "envios_por_estado": _cuenta(c["envios"], "estado"),
            "entregados_en_plazo": a_tiempo,
            "suma_coste_eur": _suma(c["envios"], "coste_eur"),
            "suma_peso_kg": _suma(c["envios"], "peso_kg")}


# ---------------------------------------------------------------------- hotel
PRECIO_BASE = {"individual": 62, "doble": 95, "suite": 185}
CANALES_HOTEL = {"web": 1.0, "agencia_online": 0.9, "telefono": 1.0, "directo": 1.05}


def generar_hotel(semilla: int) -> dict[str, Filas]:
    rnd = random.Random(semilla + 404)
    habitaciones = []
    for planta in range(1, 5):
        for n in range(1, 13):
            tipo = "suite" if n == 12 else ("individual" if n <= 3 else "doble")
            habitaciones.append({"habitacion_id": planta * 100 + n, "planta": planta,
                                 "tipo": tipo})
    reservas: Filas = []
    for hab in habitaciones:  # reservas sin solapes dentro de cada habitación
        dia = date(2026, 1, 1) + timedelta(days=rnd.randint(0, 4))
        while dia < date(2026, 9, 30):
            noches = rnd.choices([1, 2, 3, 4, 5, 7], weights=[20, 30, 22, 12, 8, 8])[0]
            canal = rnd.choices(list(CANALES_HOTEL), weights=[45, 35, 10, 10])[0]
            temporada = 1.35 if dia.month in (7, 8) else (1.1 if dia.month == 6 else 1.0)
            cancelada = rnd.random() < (0.22 if canal == "agencia_online" else 0.1)
            reservas.append({
                "reserva_id": len(reservas) + 1, "habitacion_id": hab["habitacion_id"],
                "canal": canal, "fecha_entrada": dia.isoformat(), "noches": noches,
                "precio_noche": _d(PRECIO_BASE[hab["tipo"]] * temporada
                                   * CANALES_HOTEL[canal] * rnd.uniform(0.95, 1.05)),
                "estado": "cancelada" if cancelada else "confirmada",
            })
            dia += timedelta(days=noches + rnd.choice([0, 0, 1, 2, 3, 5]))
    return {"habitaciones": habitaciones, "reservas": reservas}


def manifiesto_hotel(c: dict[str, Filas], semilla: int) -> dict[str, Any]:
    confirmadas = [f for f in c["reservas"] if f["estado"] == "confirmada"]
    ingresos = sum(Decimal(str(f["precio_noche"])) * f["noches"] for f in confirmadas)
    return {**_base("Reservas de un hotel de 48 habitaciones (entradas de enero a "
                    "septiembre de 2026). Precio por noche en euros.", c, semilla,
                    ["reservas.habitacion_id -> habitaciones.habitacion_id"]),
            "reservas_por_estado": _cuenta(c["reservas"], "estado"),
            "reservas_por_canal": _cuenta(c["reservas"], "canal"),
            "noches_confirmadas": sum(f["noches"] for f in confirmadas),
            "ingresos_confirmados": str(ingresos)}


# ----------------------------------------------------------------- biblioteca
PALABRAS_A = ["El silencio", "La ciudad", "Los años", "Un viaje", "La memoria",
              "El último invierno", "La casa", "El mapa", "Las voces", "El río",
              "La isla", "El jardín", "La noche", "El faro", "Los nombres", "La frontera",
              "El tiempo", "La luz", "El camino", "Las cartas"]
PALABRAS_B = ["del norte", "de papel", "perdidos", "en la sombra", "de los otros",
              "sin nombre", "del sur", "de cristal", "olvidados", "de agua", "en llamas",
              "de invierno", "del puerto", "dormidos", "de sal", "lejanos", "de piedra",
              "del bosque", "a medianoche", "de humo"]
GENEROS = ["novela", "ensayo", "infantil", "ciencia", "historia", "poesia", "comic"]
PLAZO_PRESTAMO_DIAS = 15


def generar_biblioteca(semilla: int) -> dict[str, Filas]:
    rnd = random.Random(semilla + 505)
    titulos = rnd.sample([f"{a} {b}" for a in PALABRAS_A for b in PALABRAS_B], k=350)
    libros = [{"libro_id": f"L{i:04d}", "titulo": t,
               "genero": rnd.choices(GENEROS, weights=[35, 12, 18, 10, 10, 5, 10])[0],
               "anio_publicacion": rnd.randint(1950, 2026)}
              for i, t in enumerate(titulos, start=1)]
    socios = [{"socio_id": s, "tipo": rnd.choices(["estudiante", "adulto", "jubilado"],
                                                   weights=[55, 30, 15])[0],
               "fecha_alta": _fecha(rnd, date(2018, 1, 1), date(2026, 6, 30)).isoformat()}
              for s in range(1, 601)]
    popularidad = [rnd.paretovariate(1.5) for _ in libros]
    prestamos: Filas = []
    for prestamo_id in range(1, 6001):
        inicio = _fecha(rnd, date(2025, 10, 1), date(2026, 9, 15))
        dias = max(1, round(rnd.gauss(12, 6)))
        devuelto = rnd.random() >= 0.04
        prestamos.append({
            "prestamo_id": prestamo_id,
            "libro_id": rnd.choices(libros, weights=popularidad)[0]["libro_id"],
            "socio_id": rnd.choice(socios)["socio_id"],
            "fecha_prestamo": inicio.isoformat(),
            "fecha_devolucion": (inicio + timedelta(days=dias)).isoformat() if devuelto
            else "",
        })
    return {"libros": libros, "socios": socios, "prestamos": prestamos}


def manifiesto_biblioteca(c: dict[str, Filas], semilla: int) -> dict[str, Any]:
    devueltos = [f for f in c["prestamos"] if f["fecha_devolucion"]]
    tarde = sum(1 for f in devueltos if (date.fromisoformat(f["fecha_devolucion"])
                                         - date.fromisoformat(f["fecha_prestamo"])).days
                > PLAZO_PRESTAMO_DIAS)
    return {**_base("Préstamos de una biblioteca pública (octubre de 2025 a septiembre de "
                    "2026). Los no devueltos no tienen fecha de devolución.", c, semilla,
                    ["prestamos.libro_id -> libros.libro_id",
                     "prestamos.socio_id -> socios.socio_id"]),
            "regla_plazo_prestamo_dias": PLAZO_PRESTAMO_DIAS,
            "prestamos_devueltos": len(devueltos),
            "prestamos_sin_devolver": len(c["prestamos"]) - len(devueltos),
            "devueltos_con_retraso": tarde,
            "libros_por_genero": _cuenta(c["libros"], "genero")}


# ------------------------------------------------------------ calidad del aire
ESTACIONES = [("Centro", "trafico"), ("Norte", "fondo"), ("Sur", "trafico"),
              ("Este", "fondo"), ("Oeste", "fondo"), ("Polígono", "industrial"),
              ("Parque", "fondo"), ("Universidad", "trafico")]
LIMITE_PM10_DIARIO = 50


def generar_calidad_aire(semilla: int) -> dict[str, Filas]:
    rnd = random.Random(semilla + 606)
    estaciones = [{"estacion_id": f"E{i:02d}", "nombre": n, "tipo": t}
                  for i, (n, t) in enumerate(ESTACIONES, start=1)]
    calima = {date(2026, 2, 14) + timedelta(days=d) for d in range(3)} | \
             {date(2026, 7, 20) + timedelta(days=d) for d in range(4)}
    mediciones: Filas = []
    for dia in range(365):
        fecha = date(2025, 10, 1) + timedelta(days=dia)
        invierno = math.cos(2 * math.pi * (fecha.timetuple().tm_yday - 15) / 365)
        laborable = fecha.weekday() < 5
        for est in estaciones:
            trafico = {"trafico": 1.4, "industrial": 1.2, "fondo": 0.8}[est["tipo"]]
            no2 = max(3, rnd.gauss(28 * trafico * (1 + 0.35 * invierno)
                                   * (1.1 if laborable else 0.75), 6))
            pm10 = max(4, rnd.gauss(22 * (1.15 if est["tipo"] == "industrial" else 1), 7))
            if fecha in calima:
                pm10 += rnd.uniform(45, 90)
            o3 = max(5, rnd.gauss(60 * (1 - 0.4 * invierno) / trafico ** 0.5, 10))

            def medida(valor: float) -> Any:
                return "" if rnd.random() < 0.02 else _d(valor, "0.1")

            mediciones.append({"medicion_id": len(mediciones) + 1,
                               "estacion_id": est["estacion_id"],
                               "fecha": fecha.isoformat(), "no2": medida(no2),
                               "pm10": medida(pm10), "o3": medida(o3)})
    return {"estaciones": estaciones, "mediciones_diarias": mediciones}


def manifiesto_calidad_aire(c: dict[str, Filas], semilla: int) -> dict[str, Any]:
    m = c["mediciones_diarias"]
    return {**_base("Calidad del aire: medias diarias de NO2, PM10 y O3 (µg/m³) en ocho "
                    "estaciones (octubre de 2025 a septiembre de 2026). Un valor vacío es "
                    "un día sin dato de ese contaminante.", c, semilla,
                    ["mediciones_diarias.estacion_id -> estaciones.estacion_id"]),
            "regla_limite_pm10_diario": LIMITE_PM10_DIARIO,
            "valores_sin_dato": {k: sum(f[k] == "" for f in m) for k in ("no2", "pm10", "o3")},
            "dias_estacion_pm10_sobre_limite": sum(
                1 for f in m if f["pm10"] != "" and f["pm10"] > LIMITE_PM10_DIARIO),
            "suma_no2": _suma(m, "no2"), "suma_pm10": _suma(m, "pm10"),
            "suma_o3": _suma(m, "o3")}


# ------------------------------------------------------------------ marketing
CAMPANAS = ["Rebajas de invierno", "San Valentín", "Primavera", "Día de la madre",
            "Verano", "Vuelta al cole", "Black Friday", "Navidad"]
CONVERSION = {"email": 0.06, "redes_sociales": 0.03, "buscadores": 0.09, "eventos": 0.15}


def generar_marketing(semilla: int) -> dict[str, Filas]:
    rnd = random.Random(semilla + 707)
    campanas: Filas = []
    for nombre in CAMPANAS:
        for canal in rnd.sample(list(CONVERSION), k=3):
            inicio = _fecha(rnd, date(2025, 10, 1), date(2026, 8, 31))
            campanas.append({
                "campana_id": f"C{len(campanas) + 1:02d}", "nombre": nombre,
                "canal": canal, "fecha_inicio": inicio.isoformat(),
                "fecha_fin": (inicio + timedelta(days=rnd.randint(7, 30))).isoformat(),
                "presupuesto_eur": _d(rnd.uniform(1500, 12000), "1"),
            })
    leads: Filas = []
    for camp in campanas:
        inicio = date.fromisoformat(camp["fecha_inicio"])
        fin = date.fromisoformat(camp["fecha_fin"])
        for _ in range(int(camp["presupuesto_eur"] / rnd.uniform(25, 60))):
            convertido = rnd.random() < CONVERSION[camp["canal"]]
            leads.append({
                "lead_id": len(leads) + 1, "campana_id": camp["campana_id"],
                "fecha": _fecha(rnd, inicio, fin).isoformat(),
                "convertido": "si" if convertido else "no",
                "importe_primera_compra": _d(rnd.uniform(20, 400)) if convertido else "",
            })
    return {"campanas": campanas, "leads": leads}


def manifiesto_marketing(c: dict[str, Filas], semilla: int) -> dict[str, Any]:
    return {**_base("Campañas de marketing y los contactos (leads) que generaron (octubre "
                    "de 2025 a septiembre de 2026). Presupuesto e importes en euros.",
                    c, semilla, ["leads.campana_id -> campanas.campana_id"]),
            "leads_por_conversion": _cuenta(c["leads"], "convertido"),
            "campanas_por_canal": _cuenta(c["campanas"], "canal"),
            "suma_presupuesto_eur": _suma(c["campanas"], "presupuesto_eur"),
            "suma_importe_primera_compra": _suma(c["leads"], "importe_primera_compra")}


DOMINIOS = {
    "academico": (generar_academico, manifiesto_academico),
    "energia": (generar_energia, manifiesto_energia),
    "rrhh": (generar_rrhh, manifiesto_rrhh),
    "incidencias": (generar_incidencias, manifiesto_incidencias),
    "logistica": (generar_logistica, manifiesto_logistica),
    "hotel": (generar_hotel, manifiesto_hotel),
    "biblioteca": (generar_biblioteca, manifiesto_biblioteca),
    "calidad_aire": (generar_calidad_aire, manifiesto_calidad_aire),
    "marketing": (generar_marketing, manifiesto_marketing),
}


# --------------------------------------------------------------------- salida
def _csv(ruta: Path, filas: Filas) -> None:
    with ruta.open("w", newline="", encoding="utf-8") as f:
        escritor = csv.DictWriter(f, fieldnames=list(filas[0]))
        escritor.writeheader()
        escritor.writerows(filas)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--semilla", type=int, default=42)
    parser.add_argument("--salida", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args(argv)

    for nombre, (generar, manifiesto) in DOMINIOS.items():
        conjunto = generar(args.semilla)
        carpeta = args.salida / nombre
        carpeta.mkdir(parents=True, exist_ok=True)
        for tabla, filas in conjunto.items():
            _csv(carpeta / f"{tabla}.csv", filas)
        (carpeta / "manifiesto.json").write_text(
            json.dumps(manifiesto(conjunto, args.semilla), ensure_ascii=False, indent=2),
            encoding="utf-8")
        print(f"{carpeta}: " + ", ".join(f"{t} ({len(f)})" for t, f in conjunto.items()))


if __name__ == "__main__":
    main()
