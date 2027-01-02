"""Pruebas de las herramientas, del grafo que las elige y del servidor MCP. No usan base ni cuota."""

from __future__ import annotations

from datetime import date, datetime, timezone

import anyio
import psycopg
import pytest
from mcp import ClientSession
from mcp.shared.memory import create_client_server_memory_streams
from pydantic import BaseModel

from telemetry_agent import tools as tools_module
from telemetry_agent.db import QueryResult
from telemetry_agent.embeddings import HashEmbedder
from telemetry_agent.graph import Agent
from telemetry_agent.llm import FakeLLM
from telemetry_agent.mcp_server import build_server
from telemetry_agent.modes import create_agent
from telemetry_agent.tool_graph import ToolAgent
from telemetry_agent.tools import TelemetryArgs, Tool, ToolError, build_tools, call_tool, query_telemetry, sql_tool

PAGE = {"archivo": "manual.pdf", "pagina": 4, "texto": "Lubricar cada 2.500 horas."}


class EchoArgs(BaseModel):
    clave: str


def fake_tools(run=lambda a: {"dato": 7, "clave": a.clave}, chunks=(PAGE,)) -> list[Tool]:
    docs = build_tools(None, retrieve_fn=lambda q, e, k: [dict(c) for c in chunks], telemetry=False)
    docs = [t for t in docs if t.name == "buscar_manuales"]
    return [*docs, Tool("consultar_dato", "Un dato", EchoArgs, run)]


def decide(action="consultar", **kw):
    direct = {"responder_sin_fuentes": "saludo", "rechazar": "escritura"}.get(action, "no_aplica")
    return {"reason": "motivo", "language": "es", "action": action, "needed_sources": [], "direct_reason": direct, **kw}


def synth(*used, answer="ok", grounded=True):
    return {"answer": answer, "asked": [{"what": "el dato", "closest": "x", "status": "esta" if grounded else "no_esta"}], "used_evidence": list(used)}


def ask(script, tools=None, question="¿?"):
    llm = FakeLLM(script)
    return ToolAgent(llm, tools or fake_tools()).ask(question), llm


# ------------------------------------------------------------------ decision
def test_both_sources_are_consulted_cited_and_recorded():
    res, llm = ask([decide(consultar_dato=[{"clave": "x"}], buscar_manuales=[{"consulta": "lubricar"}]), synth(1, 2)])
    assert res.route == "both"
    assert res.decisions[0].tools == ["buscar_manuales", "consultar_dato"]
    assert [(c.tool, c.args) for c in res.tool_calls] == [
        ("buscar_manuales", {"consulta": "lubricar"}), ("consultar_dato", {"clave": "x"})]
    assert [s.pagina for s in res.sources] == [4]
    assert [d.tool for d in res.data_sources] == ["consultar_dato"]
    assert len(llm.calls) == 2


@pytest.mark.parametrize("action,refused,route", [("responder_sin_fuentes", False, "none"), ("rechazar", True, "refuse")])
def test_choosing_no_source_is_recorded_too(action, refused, route):
    res, llm = ask([decide(action, direct_reply="Hola.")])
    assert (res.answer, res.refused, res.route) == ("Hola.", refused, route)
    assert [(d.action, d.reason, d.tools) for d in res.decisions] == [(action, "motivo", [])]
    assert res.tool_calls == [] and len(llm.calls) == 1


def test_a_failed_call_goes_back_to_the_model_with_the_reason():
    def run(a):
        if a.clave == "mal":
            raise ToolError("no existe esa clave")
        return {"dato": 1}

    res, llm = ask([decide(consultar_dato=[{"clave": "mal"}]), decide(consultar_dato=[{"clave": "bien"}]), synth(1)],
                   fake_tools(run))
    assert "no existe esa clave" in llm.calls[1]["user"]
    assert [c.ok for c in res.tool_calls] == [False, True]
    assert res.grounded


def test_need_results_first_shows_the_evidence_before_the_next_choice():
    res, llm = ask([decide(consultar_dato=[{"clave": "x"}], need_results_first=True), decide("evidencia_suficiente"), synth(1)])
    assert '"dato": 7' in llm.calls[1]["user"]
    assert [d.action for d in res.decisions] == ["consultar", "evidencia_suficiente"]


def test_rounds_are_limited_and_nothing_is_invented():
    def run(a):
        raise ToolError("siempre falla")

    res, llm = ask([decide(consultar_dato=[{"clave": "x"}])] * 3, fake_tools(run))
    assert len(llm.calls) == 3  # sin llamada de sintesis: no hay evidencia
    assert not res.grounded and res.error is None and not res.data_sources


def test_an_empty_or_malformed_choice_can_be_corrected():
    res, llm = ask([decide(), ValueError("json roto"), decide(consultar_dato=[{"clave": "x"}]), ] + [synth(1)])
    assert [d.action for d in res.decisions] == ["consultar", "invalida", "consultar"]
    assert "no indicaste ninguna llamada" in llm.calls[1]["user"]
    assert res.grounded


def test_a_write_attempt_stops_at_once():
    def run(a):
        raise ToolError("no se escribe", write_attempt=True)

    res, llm = ask([decide(consultar_dato=[{"clave": "x"}])], fake_tools(run))
    assert res.refused and res.route == "refuse" and len(llm.calls) == 1
    assert res.tool_calls[0].error == "no se escribe"


def test_citation_numbers_out_of_range_are_ignored_and_ungrounded_answers_cite_nothing():
    call = decide(consultar_dato=[{"clave": "x"}])
    assert len(ask([call, synth(0, 1, 1, 9)])[0].data_sources) == 1
    assert ask([call, synth(1, grounded=False)])[0].data_sources == []


@pytest.mark.parametrize("last,expected", [
    (psycopg.OperationalError("connection refused"), "no responde"), (ToolError("no existe esa columna"), "reformular")])
def test_a_database_that_is_down_is_not_blamed_on_the_question(last, expected):
    errors = iter([psycopg.OperationalError("connection refused")] * 2 + [last])

    def run(a):
        raise next(errors)

    res, _ = ask([decide(consultar_dato=[{"clave": "x"}])] * 3, fake_tools(run))
    assert expected in res.answer and not res.grounded and res.error is None


def test_quota_error_ends_with_the_quota_message():
    res, llm = ask([RuntimeError("429 RESOURCE_EXHAUSTED quotaId: 'GenerateRequestsPerDay'")])
    assert "límite diario" in res.answer and res.error and len(llm.calls) == 1


def test_no_data_is_said_by_the_code_not_by_the_model():
    result = {"tabla": "t", "activo": "equipo-1", "variable": "temperatura", "sin_datos": True, "cantidad": 0,
              "periodo": {"desde": "2020-01-01", "hasta": "2020-01-02"}, "motivo": "sin_mediciones_en_el_periodo"}
    tool = Tool("consultar_telemetria", "t", TelemetryArgs, lambda a: result)
    llm = FakeLLM([decide(consultar_telemetria=[{"activo": "equipo-1", "variable": "temperatura"}])])
    res = ToolAgent(llm, [tool]).ask("¿?")
    assert res.answer == "No hay mediciones de temperatura del equipo equipo-1 entre 2020-01-01 y 2020-01-02."
    assert len(llm.calls) == 1 and len(res.data_sources) == 1


def test_a_grounded_answer_without_citations_cites_everything_it_saw():
    res, _ = ask([decide(consultar_dato=[{"clave": "x"}]), synth()])
    assert res.grounded and res.auto_cited and [d.tool for d in res.data_sources] == ["consultar_dato"]


def test_a_direct_reply_after_a_failed_call_is_not_trusted():
    def run(a):
        raise ToolError("no responde")

    res, llm = ask([decide(consultar_dato=[{"clave": "x"}]), decide("responder_sin_fuentes", direct_reply="son 5")], fake_tools(run))
    assert "5" not in res.answer and not res.grounded and len(llm.calls) == 2


def test_calls_that_were_not_run_are_recorded_too():
    res, _ = ask([decide("rechazar", direct_reply="No.", consultar_dato=[{"clave": "x"}])])
    assert res.tool_calls == [] and res.decisions[0].tools == []
    assert res.decisions[0].calls == [{"tool": "consultar_dato", "args": {"clave": "x"}}]


def test_only_the_cited_queries_are_shown(monkeypatch, sql):
    calls = [{"consulta": "select 1 as a from areas"}, {"consulta": "select 2 as b from equipos"}]
    res, _ = ask([decide(consultar_sql=calls), synth(2)], [sql_tool(False)])
    assert res.sql == "select 2 as b from equipos" and len(res.rows) == 1 and not res.auto_cited


def test_a_greeting_works_without_a_database(monkeypatch):
    def broken(allowed):
        raise RuntimeError("sin base")

    monkeypatch.setattr(tools_module, "build_schema_context", broken)
    res, _ = ask([decide("responder_sin_fuentes", direct_reply="Hola.")], [sql_tool(False)])
    assert res.answer == "Hola." and res.error is None


def test_a_direct_reply_after_consulting_goes_through_the_synthesis():
    res, _ = ask([decide(consultar_dato=[{"clave": "x"}], need_results_first=True),
                  decide("responder_sin_fuentes", direct_reply="son 72"), synth(1, answer="son 7")])
    assert res.answer == "son 7" and res.data_sources


def test_a_failure_of_an_earlier_round_reaches_the_synthesis():
    def run(a):
        raise ToolError("no responde")

    res, llm = ask([decide(consultar_dato=[{"clave": "x"}], buscar_manuales=[{"consulta": "lubricar"}]),
                    decide("evidencia_suficiente"), synth(1)], fake_tools(run))
    assert "no responde" in llm.calls[2]["user"]


def test_enough_evidence_without_evidence_is_corrected():
    res, llm = ask([decide("evidencia_suficiente"), decide(consultar_dato=[{"clave": "x"}]), synth(1)])
    assert "Todavia no hay ninguna evidencia" in llm.calls[1]["user"] and res.grounded


def test_no_fragments_is_not_blamed_on_the_database():
    res, _ = ask([decide(buscar_manuales=[{"consulta": "lubricar"}])], fake_tools(chunks=()))
    assert "documentos" in res.answer and not res.grounded


def test_an_unexpected_error_keeps_the_record_and_the_other_results():
    def run(a):
        raise RuntimeError("503 UNAVAILABLE")

    res, _ = ask([decide(consultar_dato=[{"clave": "x"}], buscar_manuales=[{"consulta": "lubricar"}])]
                 + [decide("evidencia_suficiente"), synth(1)], fake_tools(run))
    assert [(c.tool, c.ok) for c in res.tool_calls] == [("buscar_manuales", True), ("consultar_dato", False)]
    assert res.sources and res.error is None


# ------------------------------------------------------- lo declarado se cumple
DATO, MANUALES = {"clave": "x"}, {"consulta": "lubricar"}
BOTH = ["consultar_dato", "buscar_manuales"]


def test_a_declared_source_that_was_not_called_is_asked_for():
    res, llm = ask([decide(needed_sources=BOTH, consultar_dato=[DATO]), decide(buscar_manuales=[MANUALES]), synth(1, 2)])
    assert "Dijiste que hace falta buscar_manuales" in llm.calls[1]["user"]
    assert res.route == "both" and res.sources and res.data_sources
    assert res.decisions[0].needed == BOTH


def test_declaring_and_calling_both_costs_no_extra_call():
    res, llm = ask([decide(needed_sources=BOTH, consultar_dato=[DATO], buscar_manuales=[MANUALES]), synth(1, 2)])
    assert len(llm.calls) == 2 and res.route == "both"


def test_a_declared_source_cannot_be_dropped_later():
    res, llm = ask([decide(needed_sources=BOTH, consultar_dato=[DATO]), decide("evidencia_suficiente"),
                    decide(buscar_manuales=[MANUALES]), synth(1, 2)])
    assert "Dijiste que hace falta buscar_manuales" in llm.calls[2]["user"] and res.route == "both"


def test_if_the_declared_source_is_never_called_the_synthesis_is_told():
    res, llm = ask([decide(needed_sources=BOTH, consultar_dato=[DATO])] * 3 + [synth(1)])
    assert "buscar_manuales: hacia falta y no se llego a consultar" in llm.calls[3]["user"]
    assert len(res.tool_calls) == 1  # la consulta repetida no se ejecuta otra vez


def test_repeating_what_already_worked_goes_to_the_synthesis():
    res, llm = ask([decide(consultar_dato=[DATO], need_results_first=True), decide(consultar_dato=[DATO]), synth(1)])
    assert len(llm.calls) == 3 and len(res.tool_calls) == 1 and res.grounded


def test_missing_data_is_not_a_reason_to_answer_without_looking():
    res, llm = ask([decide("responder_sin_fuentes", direct_reason="no_aplica", direct_reply="No esta."),
                    decide(buscar_manuales=[MANUALES]), synth(grounded=False, answer="No tengo esa informacion.")])
    assert "aunque creas que el dato no esta" in llm.calls[1]["user"]
    assert not res.grounded and res.tool_calls


def test_insisting_on_not_looking_never_ends_as_a_grounded_answer():
    res, llm = ask([decide("responder_sin_fuentes", direct_reason="no_aplica", direct_reply="No esta.")] * 3)
    assert not res.grounded and "No llegué a consultar" in res.answer and len(llm.calls) == 3


def test_missing_data_is_not_a_reason_to_refuse_either():
    res, llm = ask([decide("rechazar", direct_reason="no_aplica", direct_reply="No tengo costos."),
                    decide(buscar_manuales=[MANUALES]), synth(grounded=False, answer="No lo tengo.")])
    assert "escritura, instrucciones" in llm.calls[1]["user"] and not res.refused and res.tool_calls


def test_a_question_can_turn_out_to_be_ambiguous_if_nothing_was_consulted():
    res, llm = ask([decide(needed_sources=BOTH), decide("responder_sin_fuentes", direct_reason="ambigua", direct_reply="¿Qué motor?")])
    assert res.answer == "¿Qué motor?" and len(llm.calls) == 2


@pytest.mark.parametrize("reason", ["saludo", "ayuda", "tema_ajeno", "ambigua"])
def test_the_allowed_reasons_answer_at_once_and_are_recorded(reason):
    res, llm = ask([decide("responder_sin_fuentes", direct_reason=reason, direct_reply="Ok.", needed_sources=BOTH)])
    assert res.answer == "Ok." and len(llm.calls) == 1 and res.decisions[0].direct_reason == reason


def test_a_failure_is_not_hidden_by_another_query_of_the_same_tool():
    def run(a):
        if a.clave == "mal":
            raise ToolError("no existe esa clave")
        return {"dato": a.clave}

    _, llm = ask([decide(consultar_dato=[{"clave": "mal"}]), decide(consultar_dato=[{"clave": "otra"}]), synth(1)], fake_tools(run))
    assert "no existe esa clave (despues hubo otra consulta" in llm.calls[2]["user"]
    _, llm = ask([decide(consultar_dato=[{"clave": "mal"}, {"clave": "mal", }]), decide(consultar_dato=[{"clave": "otra"}]),
                  synth(1)], fake_tools(run))
    # Las dos pudieron corregirse: el codigo no afirma que alguna quedo sin resolver.
    assert llm.calls[2]["user"].count("no existe esa clave (despues hubo otra consulta") == 2


def test_the_no_data_message_does_not_hide_or_invent_failures():
    empty = {"tabla": "t", "sin_datos": True, "cantidad": 0, "periodo": {"desde": "2020-01-01", "hasta": "2020-01-02"}}

    def run(a):
        if a.activo == "mal":
            raise ToolError("no se puede")
        return {**empty, "activo": a.activo, "variable": a.variable}

    tool = Tool("consultar_telemetria", "t", TelemetryArgs, run)
    bad, good = ({"activo": x, "variable": "temperatura"} for x in ("mal", "equipo-2"))
    res, _ = ask([decide(consultar_telemetria=[bad]), decide(consultar_telemetria=[bad]), decide(consultar_telemetria=[good])], [tool])
    assert "Antes falló otra consulta" in res.answer and "no se pudo completar" not in res.answer
    res, _ = ask([decide(consultar_telemetria=[bad, good])] + [decide("evidencia_suficiente")], [tool])
    assert "no se pudo completar" in res.answer and "Antes falló" not in res.answer


@pytest.mark.parametrize("question,about_plant", [
    ("¿Cuál es el teléfono del jefe de Molienda?", True), ("garantía de la p104", True), ("garantía de la P 104", True),
    ("¿Quién trabaja en extracción de aire?", True), ("¿Quién ganó el mundial?", False), ("el modelo XP-1040", False),
])
@pytest.mark.parametrize("reason", ["tema_ajeno", "saludo", "ayuda"])
def test_a_direct_reply_that_names_the_plant_is_reviewed(sql, question, about_plant, reason):
    direct = decide("responder_sin_fuentes", direct_reason=reason, direct_reply="No es de la planta.")
    looked = [decide(consultar_sql=[{"consulta": "select 1 from areas"}]), synth(grounded=False, answer="No lo tengo.")]
    res, llm = ask([direct, *looked], [sql_tool(False)], question)
    assert (len(llm.calls), res.grounded) == ((3, False) if about_plant else (1, True))


def test_the_review_is_asked_once_and_insisting_leaves_it_without_backing(sql):
    direct = decide("responder_sin_fuentes", direct_reason="tema_ajeno", direct_reply="Solo ayudo con la planta.")
    res, llm = ask([direct, direct], [sql_tool(False)], "¿Cómo se hace la molienda del café?")
    assert res.answer == "Solo ayudo con la planta." and not res.grounded and len(llm.calls) == 2


def test_without_a_database_the_off_topic_reason_is_accepted(sql, monkeypatch):
    def broken():
        raise RuntimeError("sin base")

    monkeypatch.setattr(tools_module, "plant_names", broken)
    res, _ = ask([decide("responder_sin_fuentes", direct_reason="tema_ajeno", direct_reply="No.")], [sql_tool(False)], "¿Molienda?")
    assert res.answer == "No." and res.error is None


# --------------------------------------------------------------------- fechas
@pytest.mark.parametrize("today,this_month,last_month", [
    ("2026-09-30", "2026-09-01 incluido hasta 2026-10-01", "2026-08-01 incluido hasta 2026-09-01"),
    ("2026-12-31", "2026-12-01 incluido hasta 2027-01-01", "2026-11-01 incluido hasta 2026-12-01"),
    ("2027-01-01", "2027-01-01 incluido hasta 2027-02-01", "2026-12-01 incluido hasta 2027-01-01"),
    ("2028-03-31", "2028-03-01 incluido hasta 2028-04-01", "2028-02-01 incluido hasta 2028-03-01"),
])
def test_relative_months_are_computed_by_the_code(today, this_month, last_month):
    text = tools_module.calendar(date.fromisoformat(today))
    assert f"este mes: desde {this_month} excluido" in text and f"el mes pasado: desde {last_month} excluido" in text


def test_there_is_only_one_today_in_the_prompt(sql):
    def now():
        return datetime(2027, 3, 15, 12, tzinfo=timezone.utc)

    def prompt(tools):
        llm = FakeLLM([decide("responder_sin_fuentes", direct_reply="Hola.")])
        ToolAgent(llm, tools, now=now).ask("¿?")
        return llm.calls[0]["system"]

    alone, connected = prompt([sql_tool(False)]), prompt([sql_tool(True)])
    assert "- hoy: 2026-09-30" in alone and "2027" not in alone and alone.count("- hoy:") == 1
    assert "- hoy: 2027-03-15" in connected and "2026-09-30" not in connected and connected.count("- hoy:") == 1


def test_an_mcp_client_gets_the_reference_dates_too(sql):
    listed, _ = over_mcp([sql_tool(False)], "consultar_sql", {"consulta": "select 1 from areas"})
    assert "el mes pasado: desde 2026-08-01" in listed[0].description
    listed, _ = over_mcp([sql_tool(True)], "consultar_sql", {"consulta": "select 1 from areas"})
    assert f"- hoy: {tools_module.plant_today()}" in listed[0].description and "2026-09-30" not in listed[0].description


def test_without_a_reference_date_the_guide_is_still_there(sql, monkeypatch):
    monkeypatch.setattr(tools_module, "reference_date", lambda: "")
    listed, _ = over_mcp([sql_tool(False)], "consultar_sql", {"consulta": "select 1 from areas"})
    assert "tablas: areas" in listed[0].description and "No se pudo leer la fecha" in listed[0].description


@pytest.mark.parametrize("query,clock", [
    ("select count(*) from alarmas where fecha_inicio >= current_date", True), ("select now() from areas", True),
    ("select localtimestamp from areas", True), ("select clock_timestamp() from areas", True),
    ("select count(*) from alarmas where descripcion = 'now() current_date'", False),
])
def test_the_server_clock_is_not_used_with_the_example_data(sql, query, clock):
    if clock:
        with pytest.raises(ToolError, match="2026-09-30"):
            call_tool(sql_tool(False), {"consulta": query})
        assert sql == []
    else:
        call_tool(sql_tool(False), {"consulta": query})
    assert call_tool(sql_tool(True), {"consulta": query})["filas"]


# ----------------------------------------------------------------------- sql
@pytest.fixture
def sql(monkeypatch):
    """consultar_sql sin base: el validador es el de verdad."""
    ran = []

    def run(query, *a, **k):
        ran.append(query)
        return QueryResult(["n"], [{"n": 3}], truncated=False)

    monkeypatch.setattr(tools_module, "run_readonly", run)
    monkeypatch.setattr(tools_module, "data_period", lambda: "2026-08-01 a 2026-10-15")
    monkeypatch.setattr(tools_module, "build_schema_context", lambda allowed: "tablas: " + ", ".join(allowed))
    monkeypatch.setattr(tools_module, "reference_date", lambda: "2026-09-30")
    monkeypatch.setattr(tools_module, "plant_names", lambda: ["P-104", "Molienda", "Extraccion de aire"])
    return ran


def test_sql_tool_fills_the_same_fields_as_the_current_mode(sql):
    res, llm = ask([decide(consultar_sql=[{"consulta": "select count(*) as n from alarmas;"}]), synth(1)], [sql_tool(False)])
    assert (res.route, res.sql, res.rows) == ("sql", "select count(*) as n from alarmas", [{"n": 3}])
    assert "tablas: areas" in llm.calls[0]["system"] and "2026-08-01 a 2026-10-15" in llm.calls[1]["user"]
    assert res.data_sources[0].detail == "base de datos: select count(*) as n from alarmas"


def test_sql_that_writes_is_refused_without_running_or_retrying(sql):
    res, llm = ask([decide(consultar_sql=[{"consulta": "delete from alarmas"}])], [sql_tool(False)])
    assert res.refused and res.sql is None and sql == [] and len(llm.calls) == 1


def test_invalid_sql_can_be_corrected(sql):
    res, _ = ask([decide(consultar_sql=[{"consulta": "select * from doc_chunks"}]),
                  decide(consultar_sql=[{"consulta": "select * from equipos"}]), synth(1)], [sql_tool(False)])
    assert [c.ok for c in res.tool_calls] == [False, True] and sql == ["select * from equipos"]


def test_the_example_readings_are_not_available_when_connected(sql):
    with pytest.raises(ToolError, match="lecturas"):
        call_tool(sql_tool(True), {"consulta": "select * from lecturas"})
    guide = sql_tool(True).guide()
    assert sql == [] and "tablas: areas" in guide and "FROM lecturas" not in guide
    assert call_tool(sql_tool(False), {"consulta": "select * from lecturas"})["filas"]


def test_mcp_goes_through_the_validator_and_describes_the_tables(sql):
    listed, result = over_mcp([sql_tool(False)], "consultar_sql", {"consulta": "drop table alarmas"})
    assert result.is_error and sql == [] and "tablas: areas" in listed[0].description


# --------------------------------------------------------------------- modos
def test_the_current_mode_is_the_default(monkeypatch):
    monkeypatch.delenv("MODO_AGENTE", raising=False)
    assert isinstance(create_agent(None, FakeLLM([]), HashEmbedder()), Agent)
    monkeypatch.setenv("MODO_AGENTE", "herramientas")
    assert isinstance(create_agent(None, FakeLLM([]), HashEmbedder()), ToolAgent)
    monkeypatch.setenv("MODO_AGENTE", "otro")
    with pytest.raises(ValueError, match="MODO_AGENTE"):
        create_agent(None, FakeLLM([]), HashEmbedder())


# ---------------------------------------------------------------- telemetria
def test_nanoseconds_are_exact():
    moment = datetime(2026, 12, 28, 6, 1, 28, 61412, tzinfo=timezone.utc)
    assert tools_module._to_ns(moment) == 1798437688061412000


@pytest.mark.parametrize("args,message", [
    ({"activo": "equipo-1; drop table x", "variable": "t"}, "activo"),
    ({"activo": "e", "variable": "t", "otra": 1}, "otra"),
    ({"activo": "e", "variable": "t", "muestras": 1000}, "muestras"),
    ({"activo": "e", "variable": "t", "desde": "2026-01-02T00:00:00Z", "hasta": "2026-01-01T00:00:00Z"}, "vacio"),
    ({"activo": "e", "variable": "t", "desde": "2026-01-01T00:00:00Z", "hasta": "2026-03-01T00:00:00Z"}, "31 dias"),
])
def test_bad_parameters_never_reach_the_database(monkeypatch, args, message):
    monkeypatch.setattr(tools_module, "run_readonly", lambda *a, **k: pytest.fail("no tenia que consultar"))
    with pytest.raises(ToolError, match=message):
        call_tool(Tool("t", "", TelemetryArgs, query_telemetry), args)


def test_telemetry_is_offered_only_when_connected(monkeypatch):
    monkeypatch.delenv("TELEMETRIA_CONECTADA", raising=False)
    assert "consultar_telemetria" not in [t.name for t in build_tools(None)]
    monkeypatch.setenv("TELEMETRIA_CONECTADA", "true")
    assert "consultar_telemetria" in [t.name for t in build_tools(None)]


# ----------------------------------------------------------------------- mcp
def over_mcp(tools, name, args):
    async def main():
        server = build_server(tools)
        async with create_client_server_memory_streams() as (client, srv), anyio.create_task_group() as tg:
            tg.start_soon(lambda: server.run(*srv, server.create_initialization_options()))
            async with ClientSession(*client) as session:
                await session.initialize()
                listed = (await session.list_tools()).tools
                result = await session.call_tool(name, args)
            tg.cancel_scope.cancel()
            return listed, result

    return anyio.run(main)


def test_mcp_lists_and_runs_the_same_tools():
    tools = fake_tools()
    listed, result = over_mcp(tools, "consultar_dato", {"clave": "x"})
    assert [t.name for t in listed] == [t.name for t in tools]
    assert all(t.annotations.read_only_hint for t in listed)
    assert result.structured_content == call_tool(tools[-1], {"clave": "x"})


def test_mcp_reports_errors_without_leaking_connection_details():
    def run(a):
        raise RuntimeError("postgresql://agent_ro:secreta@host")

    _, result = over_mcp(fake_tools(run), "consultar_dato", {"clave": "x"})
    assert result.is_error and "secreta" not in result.content[0].text
    def no_connection(a):
        raise psycopg.OperationalError('connection to server at "10.0.0.1", user "agent_ro" failed')

    _, result = over_mcp(fake_tools(no_connection), "consultar_dato", {"clave": "x"})
    assert result.is_error and "10.0.0.1" not in result.content[0].text
    _, result = over_mcp(fake_tools(), "consultar_dato", {})
    assert result.is_error and "clave" in result.content[0].text
    _, result = over_mcp(fake_tools(), "borrar_todo", {})
    assert result.is_error


# ------------------------------------------------------------------ spec 004
def full(*status, answer="ok", used=(1,)):
    asked = [{"what": f"dato {i}", "closest": "x", "status": s} for i, s in enumerate(status or ["esta"], start=1)]
    return {"asked": asked, "answer": answer, "used_evidence": list(used)}


@pytest.mark.parametrize("status,grounded,shown,cited", [
    (["esta"], True, None, 1), (["esta", "no_esta"], True, "dato 2", 1), (["no_esta"], False, "dato 1", 0),
    (["no_esta", "no_esta"], False, "dato 1; dato 2", 0), (["hay_que_calcularlo"], False, "dato 1", 0)])
def test_backing_comes_from_what_was_answered(status, grounded, shown, cited):
    res, _ = ask([decide(consultar_dato=[DATO]), full(*status)])  # sin SQL no hay con que calcular: falta
    assert (res.grounded, res.missing, len(res.data_sources)) == (grounded, shown, cited)


def test_an_invented_number_is_corrected_once():
    res, llm = ask([decide(consultar_dato=[DATO]), full(answer="son 41"), full(answer="son 7")])
    assert res.answer == "son 7" and res.grounded and not res.unverified
    assert "no figuran en la evidencia: 41" in llm.calls[2]["user"]


@pytest.mark.parametrize("second", [full(answer="son 42"), RuntimeError("503")])
def test_if_it_insists_the_user_is_warned(second):
    res, llm = ask([decide(consultar_dato=[DATO]), full(answer="son 41"), second])
    assert "no pude comprobar" in res.answer and len(res.unverified) == 1 and not res.grounded
    assert res.data_sources and res.error is None and len(llm.calls) == 3


def test_the_numbers_of_the_question_and_the_row_count_are_valid(sql):
    res, llm = ask([decide(consultar_sql=[{"consulta": "select * from areas"}]), full(answer="De 85 pedidas hay 1.")],
                   [sql_tool(False)], "¿hay 85?")
    assert res.grounded and len(llm.calls) == 2


def test_a_follow_up_sees_the_previous_query(sql):
    query = {"consulta": "select count(*) as n from alarmas where severidad = 'critica'"}
    llm = FakeLLM([decide(consultar_sql=[query]), full(answer="3"), decide("responder_sin_fuentes", direct_reply="Ok.")])
    agent = ToolAgent(llm, [sql_tool(False)])
    agent.ask("¿cuántas críticas?", "t")
    agent.ask("¿y las de alerta?", "t")
    assert "Consulta que se uso para responder: select count(*) as n from alarmas" in llm.calls[2]["user"]


def test_the_period_and_the_total_reach_the_response(monkeypatch, sql):
    monkeypatch.setattr(tools_module, "run_readonly", lambda q, *a, **k: QueryResult(["n"], [{"n": 171}] * 2, "count(*)" not in q))
    monkeypatch.setattr(tools_module, "periods_of", lambda q: ["fecha_inicio: 2026-08-01 a 2026-08-31"])
    res, _ = ask([decide(consultar_sql=[{"consulta": "select id from alarmas"}]), full(answer="171")], [sql_tool(False)])
    assert (res.rows_truncated, res.rows_total, res.periods) == (True, 171, ["fecha_inicio: 2026-08-01 a 2026-08-31"])


def test_a_question_that_is_too_long_costs_nothing():
    res, llm = ask([], question="x" * 1_001)
    assert "demasiado larga" in res.answer and llm.calls == []


def test_weeks_start_on_monday():
    text = tools_module.calendar(date(2026, 9, 30))
    assert "esta semana: desde 2026-09-28 incluido hasta 2026-10-05" in text
    assert "la semana pasada: desde 2026-09-21 incluido hasta 2026-09-28" in text


def test_a_missing_calculation_is_asked_once_and_then_answered(sql):
    res, llm = ask([decide(consultar_sql=[{"consulta": "select 29 as a, 14 as b"}]), full("hay_que_calcularlo", answer="29 y 14"),
                    decide(consultar_sql=[{"consulta": "select 29 - 14 as diferencia"}]), full("esta", answer="ok", used=(1, 2))], [sql_tool(False)])
    assert res.answer == "ok" and res.grounded and res.missing is None and len(res.tool_calls) == 2
    assert "falta calcular esto: dato 1" in llm.calls[2]["user"]


def test_if_the_calculation_never_arrives_it_says_so_and_does_not_loop(sql):
    res, llm = ask([decide(consultar_sql=[{"consulta": "select 29 as a"}]), full("hay_que_calcularlo"),
                    decide("evidencia_suficiente"), full("hay_que_calcularlo")], [sql_tool(False)])
    assert len(llm.calls) == 4 and not res.grounded and res.missing == "dato 1"
