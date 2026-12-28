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
