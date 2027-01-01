"""La ficha y los limites de los equipos con telemetria. Las que usan base crean el esquema del middleware y lo borran."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from telemetry_agent import equipment
from telemetry_agent.db import QueryResult, connect_admin
from telemetry_agent.embeddings import HashEmbedder
from telemetry_agent.llm import FakeLLM
from telemetry_agent.tool_graph import ToolAgent
from telemetry_agent.tools import ToolError, build_tools, call_tool, telemetry_guide
from test_tools import decide, over_mcp

KNOWN = {"equipo-10": {"activo": "equipo-10", "codigo": "M-309", "nombre": "Motor", "tipo": "motor", "area": "Molienda", "estado": "operativo"},
         "equipo-9": {"activo": "equipo-9", "codigo": "M-999", "nombre": None, "tipo": None, "area": None, "estado": None}}


@pytest.mark.parametrize("name,asset", [
    ("equipo-10", "equipo-10"), ("M-309", "equipo-10"), ("m309", "equipo-10"), ("M-310", None), ("equipo-1", None)])
def test_an_asset_is_found_by_either_name(name, asset):
    assert equipment.find_asset(name, KNOWN) == asset
    assert equipment.find_asset(name, None) is None


def test_two_assets_with_the_same_code_are_not_guessed():
    twice = {**KNOWN, "equipo-8": {**KNOWN["equipo-10"], "activo": "equipo-8"}}
    assert equipment.find_asset("M-309", twice) is None


def test_the_card_never_hides_that_it_is_missing():
    assert equipment.card("equipo-10", None) == {}  # sin registro: como antes
    assert equipment.card("equipo-10", KNOWN)["ficha"]["tipo"] == "motor"
    for asset in ("equipo-1", "equipo-9"):  # sin registrar, y registrado con un codigo que no existe
        out = equipment.card(asset, KNOWN)
        assert out["ficha"] is None and "no lo supongas" in out["aclaracion"]


def limits(monkeypatch, *rows):
    found = [dict(zip(("unidad", "umbral_alerta", "umbral_critico"), r)) for r in rows]
    monkeypatch.setattr(equipment, "run_readonly", lambda *a, **k: QueryResult([], found, False))


@pytest.mark.parametrize("sensor,unit,last,highest,expected", [
    (("bar", 8.5, 10.5), "kPa", 150, 170, ("normal", "normal")),
    (("bar", 8.5, 10.5), "kPa", 849.9, 850, ("normal", "alerta")),
    (("C", 80.0, 95.0), "°C", 79.9, 81, ("normal", "alerta")),
    (("C", 80.0, 95.0), "°C", 95, 95, ("critica", "critica")),
    (("mm/s", 4.5, 7.1), "mm/s", 5, 8, ("alerta", "critica")),
])
def test_the_code_compares_in_the_same_unit(monkeypatch, sensor, unit, last, highest, expected):
    limits(monkeypatch, sensor)
    out = equipment.compare("X-1", "v", unit, last, highest)
    assert tuple(out["comparacion_con_los_limites"].values()) == expected
    assert out["limites"]["unidad"] == unit and ("en_la_ficha" in out["limites"]) == (sensor[0] == "bar")


@pytest.mark.parametrize("rows,why", [
    ([], "no tiene limites"), ([("A", 10.0, 12.0)], "no se pueden comparar"), ([("C", 80.0, 95.0)] * 2, "mas de un sensor")])
def test_without_a_comparable_limit_it_does_not_compare(monkeypatch, rows, why):
    limits(monkeypatch, *rows)
    out = equipment.compare("X-1", "v", "°C", 200, 200)
    assert out["limites"] is None and why in out["motivo_sin_limites"] and "comparacion_con_los_limites" not in out


# ------------------------------------------------------------------ con base
NOW = datetime(2026, 12, 28, 12, tzinfo=timezone.utc)
PERIOD = {"desde": (NOW - timedelta(minutes=5)).isoformat(), "hasta": NOW.isoformat()}


@pytest.fixture
def connected(db_available):
    """El esquema que deja el middleware. Devuelve la funcion que crea el registro."""
    if not db_available:
        pytest.skip("No hay base cargada.")
    with connect_admin() as conn:
        if conn.execute("select to_regnamespace('telemetria')").fetchone()[0]:
            pytest.skip("La base ya tiene el esquema telemetria: no se toca.")
        conn.execute("""create schema telemetria;
            create table telemetria.mediciones (hora timestamptz, ts_ns bigint, fuente text, activo text, variable text, unidad text, valor float8);
            grant usage on schema telemetria to agent_ro; grant select on telemetria.mediciones to agent_ro""")
        for asset, variable, unit, values in (("equipo-10", "temperatura", "°C", (82.0, 79.5)), ("compresor-1", "presion", "kPa", (150.0, 120.0)),
                                              ("equipo-1", "temperatura", "°C", (-10.0, -9.0)), ("equipo-10", "velocidad", "rad/s", (190.0, 191.0))):
            for i, value in enumerate(values):
                at = NOW - timedelta(seconds=60 - i)
                conn.execute("insert into telemetria.mediciones values (%s, %s, 'f', %s, %s, %s, %s)",
                             (at, int(at.timestamp()) * 10**9, asset, variable, unit, value))

    def register(*pairs):
        with connect_admin() as conn:
            conn.execute("create table telemetria.equipos (activo text primary key, codigo text not null unique)")
            conn.execute("grant select on telemetria.equipos to agent_ro")
            for pair in pairs:
                conn.execute("insert into telemetria.equipos values (%s, %s)", pair)

    yield register
    with connect_admin() as conn:
        conn.execute("drop schema telemetria cascade")


def telemetry_tool():
    tools = build_tools(HashEmbedder(), telemetry=True)
    return tools, next(t for t in tools if t.name == "consultar_telemetria")


def query(name, variable="temperatura"):
    return call_tool(telemetry_tool()[1], {"activo": name, "variable": variable, **PERIOD})


def test_both_names_give_the_same_reading_card_and_limits(connected):
    connected(("equipo-10", "M-309"), ("compresor-1", "C-201"))
    out = query("M-309")
    assert out == query("equipo-10") == query("m309")
    assert out["ficha"]["tipo"] == "motor" and out["limites"] == {"alerta": 80.0, "critico": 95.0, "unidad": "°C"}
    assert out["comparacion_con_los_limites"] == {"ultima_medicion": "normal", "maximo_del_periodo": "alerta"}
    pressure = query("C-201", "presion")
    assert pressure["limites"]["alerta"] == 850 and pressure["limites"]["en_la_ficha"]["alerta"] == 8.5
    assert pressure["comparacion_con_los_limites"]["maximo_del_periodo"] == "normal"
    assert "no tiene limites de velocidad" in query("M-309", "velocidad")["motivo_sin_limites"]
    tools, _ = telemetry_tool()
    _, over = over_mcp(tools, "consultar_telemetria", {"activo": "M-309", "variable": "temperatura", **PERIOD})
    assert over.structured_content == out


def test_an_unregistered_asset_says_so(connected):
    connected(("equipo-10", "M-309"))
    out = query("equipo-1")
    assert out["ficha"] is None and "no lo supongas" in out["aclaracion"] and "limites" not in out and out["cantidad"] == 2
    guide = telemetry_guide()
    assert "equipo-10 = M-309 (motor)" in guide and "equipo-1 (sin ficha)" in guide


def test_without_the_registry_nothing_changes(connected):
    out = query("equipo-10")
    assert out["cantidad"] == 2 and not {"ficha", "aclaracion", "limites"} & set(out)
    assert "ficha" not in telemetry_guide()
    with pytest.raises(ToolError, match="No se sabe que equipo.*equipo-10"):
        query("M-309")


def test_plant_equipment_without_telemetry_is_not_called_unknown(connected):
    connected(("equipo-10", "M-309"))
    assert query("P-101")["motivo"] == "equipo_de_la_planta_sin_telemetria"
    with pytest.raises(ToolError, match="No se sabe que equipo"):
        query("Z-900")
    llm = FakeLLM([decide(consultar_telemetria=[{"activo": "P-101", "variable": "temperatura"}])])
    res = ToolAgent(llm, telemetry_tool()[0]).ask("¿Qué temperatura tiene la P-101?")
    assert res.answer == "El equipo P-101 está en la planta, pero no tiene telemetría en vivo." and res.data_sources


def test_no_data_names_the_equipment_by_its_code(connected):
    connected(("equipo-10", "M-309"))
    old = {"desde": "2020-01-01T00:00:00Z", "hasta": "2020-01-02T00:00:00Z"}
    llm = FakeLLM([decide(consultar_telemetria=[{"activo": "M-309", "variable": "temperatura", **old}])])
    assert "del equipo M-309 (equipo-10) entre" in ToolAgent(llm, telemetry_tool()[0]).ask("¿?").answer
