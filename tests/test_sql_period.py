"""El periodo que se muestra sale de la consulta (P-01). Las cuentas las resuelve PostgreSQL; aca, una tabla fija."""

from __future__ import annotations

from datetime import datetime

import pytest

from telemetry_agent.sql_period import queried_periods
from telemetry_agent.tools import periods_of

SUMS = {"CAST('2026-09-30' AS DATE) - INTERVAL '10 DAYS'": "2026-09-20", "CAST('2026-09-30' AS DATE) - INTERVAL '10 days'": "2026-09-20"}


def fixed(expressions):
    return [datetime.fromisoformat(SUMS.get(e) or e.split("'")[1][:16]) for e in expressions]


@pytest.mark.parametrize("where,expected", [
    ("fecha_inicio >= '2026-08-01' and fecha_inicio < '2026-09-01'", ["fecha_inicio: 2026-08-01 a 2026-08-31"]),
    ("'2026-08-01' <= fecha_inicio and '2026-09-01' > fecha_inicio", ["fecha_inicio: 2026-08-01 a 2026-08-31"]),
    ("fecha_inicio >= date '2026-09-30' - interval '10 days'", ["fecha_inicio: desde 2026-09-20"]),
    ("fecha_inicio < '2026-09-01'", ["fecha_inicio: hasta 2026-08-31"]),
    ("fecha_inicio::date = '2026-09-29'", ["fecha_inicio: 2026-09-29"]),
    ("fecha_cierre between '2026-08-01' and '2026-08-31'", ["fecha_cierre: 2026-08-01 a 2026-08-31"]),
    # Con hora, "<= dia 31" corta a las 00:00 y deja afuera el ultimo dia: se tiene que notar.
    ("fecha_inicio between '2026-08-01' and '2026-08-31'", ["fecha_inicio: 2026-08-01 a 2026-08-31 00:00"]),
    ("fecha_cierre > '2026-08-01'", ["fecha_cierre: desde 2026-08-02"]),
    ("fecha_inicio >= '2026-09-29 18:00'", ["fecha_inicio: desde 2026-09-29 18:00"]),
    ("severidad = 'critica'", []),
    ("descripcion = '2026-09-01 lista'", []),
    ("date_trunc('month', fecha_inicio) = '2026-09-01'", []),  # no es un dia: mostrarlo asi seria falso
    ("not (fecha_inicio >= '2026-09-01')", []),
    ("fecha_inicio >= '2026-09-01' or severidad = 'critica'", []),
    ("(fecha_inicio >= '2026-09-01') is false", []),
    ("(fecha_inicio >= '2026-09-01') = false", []),
    ("(fecha_inicio at time zone 'UTC')::date = '2026-09-01'", []),
    ("(fecha_inicio at time zone 'America/Argentina/Buenos_Aires')::date = '2026-09-01'", ["fecha_inicio: 2026-09-01"]),
    ("fecha_inicio = '2026-09-01'", ["fecha_inicio: 2026-09-01 00:00"]),  # solo las 00:00
    ("fecha_inicio >= '2026-09-01' and fecha_fin >= '2026-09-05' and fecha_inicio < '2026-10-01' and fecha_fin < '2026-09-11'",
     ["fecha_inicio: 2026-09-01 a 2026-09-30", "fecha_fin: 2026-09-05 a 2026-09-10"]),
    ("(severidad = 'critica' or severidad = 'alerta') and (fecha_inicio >= '2026-09-01')", ["fecha_inicio: desde 2026-09-01"]),
])
def test_period_of_a_condition(where, expected):
    assert queried_periods(f"select count(*) from alarmas where {where}", fixed) == expected


def test_two_periods_and_a_calendar():
    two = ("select count(*) filter (where fecha_inicio >= '2026-08-01' and fecha_inicio < '2026-09-01') a, "
           "count(*) filter (where fecha_inicio >= '2026-09-01' and fecha_inicio < '2026-10-01') b from alarmas")
    assert queried_periods(two, fixed) == [
        "fecha_inicio (en una parte): 2026-08-01 a 2026-08-31", "fecha_inicio (en una parte): 2026-09-01 a 2026-09-30"]
    days = "select d from generate_series(date '2026-09-01', date '2026-09-30', interval '1 day') d"
    assert queried_periods(days, fixed) == ["dias: 2026-09-01 a 2026-09-30"]


def test_a_name_given_with_as_keeps_its_type():
    base = "with s as (select {} as {} from alarmas) select count(*) from s where {} > '2026-08-31' and {} <= '2026-09-30'"
    assert queried_periods(base.format("fecha_inicio::date", *["dia"] * 3), fixed) == ["dia: 2026-09-01 a 2026-09-30"]
    assert queried_periods(base.format("date_trunc('week', fecha_inicio)", *["semana"] * 3), fixed) == []
    assert queried_periods(base.format("fecha_inicio::date", *["fecha_inicio"] * 3), fixed) == []  # no se sabe cual es


def test_the_database_solves_the_arithmetic(db_available):
    if not db_available:
        pytest.skip("No hay base cargada.")
    query = "select 1 from alarmas where fecha_inicio >= date '2026-03-31' - interval '1 month' and fecha_inicio < '2026-03-01 00:00-03'"
    assert periods_of(query) == ["fecha_inicio: 2026-02-28"]


def test_if_it_cannot_be_read_the_query_still_works(monkeypatch):
    def broken(*a, **k):
        raise RuntimeError("sin base")

    monkeypatch.setattr("telemetry_agent.tools.run_readonly", broken)
    assert periods_of("select 1 from alarmas where fecha_inicio >= '2026-09-01'") == []
