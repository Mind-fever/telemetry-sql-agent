"""Las herramientas del modo solo contra la base de ejemplo: mismo resultado desde el grafo y desde MCP."""

from __future__ import annotations

import pytest

from telemetry_agent.db import run_readonly
from telemetry_agent.embeddings import HashEmbedder
from telemetry_agent.llm import FakeLLM
from telemetry_agent.tool_graph import ToolAgent
from telemetry_agent.tools import ToolError, build_tools, call_tool
from test_tools import decide, over_mcp, synth

COUNT = {"consulta": "select severidad, count(*) as n from alarmas group by severidad order by severidad"}


@pytest.fixture(autouse=True)
def _need_db(db_available):
    if not db_available:
        pytest.skip("No hay base cargada.")


@pytest.fixture
def tools():
    return build_tools(HashEmbedder(), telemetry=False)


def test_alone_it_offers_manuals_and_sql(tools):
    assert [t.name for t in tools] == ["buscar_manuales", "consultar_sql"]


def test_graph_and_mcp_return_the_same(tools):
    llm = FakeLLM([decide(consultar_sql=[COUNT], buscar_manuales=[{"consulta": "lubricar rodamientos"}]), synth(1)])
    res = ToolAgent(llm, tools).ask("¿?")
    direct = run_readonly(COUNT["consulta"]).rows
    assert res.rows == direct and len(direct) == 2
    assert "Tabla alarmas" in llm.calls[0]["system"] and "P-101" in llm.calls[0]["system"]
    for call in res.tool_calls:
        listed, over = over_mcp(tools, call.tool, call.args)
        assert over.structured_content == call.result
    assert "Tabla alarmas" in listed[1].description


def test_a_database_error_reaches_the_model_and_a_long_result_is_cut(tools):
    with pytest.raises(ToolError, match="no existe|does not exist"):
        call_tool(tools[1], {"consulta": "select no_existe from equipos"})
    cut = call_tool(tools[1], {"consulta": "select * from lecturas"})
    assert cut["recortado"] and len(cut["filas"]) == 50


def test_a_cut_result_says_how_many_rows_there_are(tools):
    cut = call_tool(tools[1], {"consulta": "select * from alarmas -- todas"})
    assert cut["recortado"] and cut["filas_en_total"] == run_readonly("select count(*) as n from alarmas").rows[0]["n"]
    assert "filas_en_total" not in call_tool(tools[1], {"consulta": "select * from areas"})
    twice = call_tool(tools[1], {"consulta": "select a.id, b.id from alarmas a cross join alarmas b"})
    assert twice["filas_en_total"] == cut["filas_en_total"] ** 2


def test_a_huge_text_is_cut(tools):
    query = "select string_agg(l.valor::text, ' ') as todo from lecturas l"
    out = call_tool(tools[1], {"consulta": query})
    assert out["textos_acortados"] and len(out["filas"][0]["todo"]) < 1_100 and not out["recortado"]


def test_days_without_alarms_can_be_asked(tools):
    out = call_tool(tools[1], {"consulta": (
        "select d::date as dia from generate_series(date '2026-09-01', date '2026-09-30', interval '1 day') d where not exists "
        "(select 1 from alarmas where severidad = 'critica' and fecha_inicio::date = d::date) order by 1")})
    assert [r["dia"] for r in out["filas"]] == ["2026-09-22", "2026-09-29"]
    assert out["periodo_consultado"] == ["dias: 2026-09-01 a 2026-09-30"]


def test_columns_with_the_same_name_are_both_kept(tools):
    out = call_tool(tools[1], {"consulta": "select e.nombre, ar.nombre from equipos e join areas ar on ar.id = e.area_id limit 1"})
    assert out["columnas"] == ["nombre", "nombre_2"] and out["filas"][0]["nombre"] != out["filas"][0]["nombre_2"]


def test_only_the_rows_that_are_shown_travel(tools):
    import tracemalloc

    tracemalloc.start()
    out = call_tool(tools[1], {"consulta": "select g, g as b from generate_series(1, 300000) g"})
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert out["filas_en_total"] == 300_000 and peak < 5_000_000


def test_a_very_wide_row_is_cut_too(tools):
    columns = ", ".join(f"t c{i}" for i in range(300))
    out = call_tool(tools[1], {"consulta": f"with x as (select string_agg(id::text, ',') as t from lecturas) select {columns} from x"})
    assert out["textos_acortados"] and len(str(out["filas"][0])) < 45_000


@pytest.mark.parametrize("query", ["select 'today'::date from areas", "select 1 from alarmas where fecha_inicio >= 'yesterday'"])
def test_a_text_that_means_today_is_the_server_clock_too(tools, query):
    with pytest.raises(ToolError, match="2026-09-30"):
        call_tool(tools[1], {"consulta": query})


def test_the_evidence_says_what_each_column_means(tools):
    sql = next(t for t in tools if t.name == "consultar_sql")
    out = call_tool(sql, {"consulta": "select t.nombre as tecnico from ordenes_mantenimiento o join tecnicos t on t.id = o.tecnico_id where o.id = 24"})
    assert out["significado_de_columnas"]["ordenes_mantenimiento.tecnico_id"] == "Tecnico asignado (tecnicos.id)."
    assert "ordenes_mantenimiento.fecha_cierre" not in out["significado_de_columnas"]
    one_table = call_tool(sql, {"consulta": "select umbral_critico as limite from sensores limit 1"})
    assert "critica" in one_table["significado_de_columnas"]["sensores.umbral_critico"]


def test_a_number_from_a_column_description_is_not_evidence(tools):
    # El significado de equipos.codigo nombra a la P-101 como ejemplo.
    llm = FakeLLM([decide(consultar_sql=[{"consulta": "select codigo from equipos where codigo = 'V-402'"}]), synth(1, answer="Hay 301."), synth(1, answer="Hay 301.")])
    assert ToolAgent(llm, tools).ask("¿?").unverified == ["301"]
