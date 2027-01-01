"""Que significa cada columna del resultado, seguida desde la consulta. Sin base."""

import pytest

from telemetry_agent.sql_meaning import column_meanings

C = {("tecnicos", ""): "Gente.", ("tecnicos", "nombre"): "Nombre.", ("tecnicos", "id"): "Id.",
     ("ordenes", ""): "Trabajos.", ("ordenes", "tecnico_id"): "Tecnico asignado.", ("ordenes", "horas"): "Horas de trabajo.", ("ordenes", "id"): "Id.",
     ("turnos", "suplente_id"): "Suplente."}
JOIN = "from ordenes o join tecnicos t on t.id = o.tecnico_id"


@pytest.mark.parametrize("sql", [
    f"select t.nombre as autorizo {JOIN}", f"select nombre as autorizo {JOIN}",
    "select t.nombre as autorizo from ordenes o, tecnicos t where o.tecnico_id = t.id",
    f"with x as (select t.nombre as n {JOIN}) select n as autorizo from x",
    f"select s.n as autorizo from (select t.nombre as n {JOIN}) s",
    f"select t.nombre as autorizo {JOIN} union all select 'otro'"])
def test_a_person_carries_the_role_of_the_key_that_joined_them(sql):
    assert "Tecnico asignado." in column_meanings(sql, ["autorizo"], C)["autorizo"]


def test_each_alias_of_the_same_table_has_its_own_role():
    sql = "select a.nombre as x, b.nombre as y from ordenes o join tecnicos a on a.id = o.tecnico_id join turnos u on true join tecnicos b on b.id = u.suplente_id"
    out = column_meanings(sql, ["x", "y"], C)
    assert "asignado" in out["x"] and "Suplente" not in out["x"] and "Suplente" in out["y"] and "asignado" not in out["y"]


def test_without_a_join_there_is_no_role_but_the_table_is_explained():
    assert column_meanings("select nombre as jefe from tecnicos", ["jefe"], C) == {"jefe": "Nombre. Tabla tecnicos: Gente."}


def test_a_calculation_shows_what_it_is_made_of():
    out = column_meanings("select avg(o.horas) as parada, count(*) from ordenes o", ["parada", "count"], C)
    assert out["parada"].startswith("Cuenta: AVG(o.horas). Usa o.horas: Horas de trabajo.") and out["count"] == "Cuenta: COUNT(*)."


def test_star_is_read_by_name():
    assert "Horas de trabajo." in column_meanings("select * from ordenes", ["id", "horas"], C)["horas"]


@pytest.mark.parametrize("sql", ["select z.nombre as a from ordenes o", "select (select nombre from tecnicos limit 1) as a from ordenes",
                                 "with recursive r as (select n from r) select n as a from r", "select id as a from ordenes o join tecnicos t on true"])
def test_what_cannot_be_followed_is_not_guessed(sql):
    assert column_meanings(sql, ["a"], C) == {}


def test_each_table_is_explained_once():
    out = column_meanings("select id, horas from ordenes", ["id", "horas"], C)
    assert out == {"id": "Id. Tabla ordenes: Trabajos.", "horas": "Horas de trabajo. Tabla ordenes."}
