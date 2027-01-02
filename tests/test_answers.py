"""Respuestas guardadas (P-05): cuando se usan y, sobre todo, cuando no."""

from __future__ import annotations

import json

import pytest

from telemetry_agent.answers import CachedAgent
from telemetry_agent.llm import FakeLLM
from telemetry_agent.tool_graph import ToolAgent
from telemetry_agent.tools import ToolError
from test_tools import DATO, decide, fake_tools, synth

LOOK = decide(consultar_dato=[DATO])


def cached(script, tools=None, mark=lambda: "v1", examples=None):
    llm = FakeLLM(script)
    return CachedAgent(ToolAgent(llm, tools or fake_tools()), examples, current=mark), llm


def test_a_repeated_question_costs_no_calls_and_can_be_followed_up():
    agent, llm = cached([LOOK, synth(1, answer="son 7"), LOOK, synth(1, answer="son 7 tambien")])
    first = agent.ask("¿Cuántas  hubo?", "a")
    again = agent.ask("cuántas hubo", "b")
    assert (first.cached, again.cached, again.answer, len(llm.calls)) == (False, True, "son 7", 2)
    agent.ask("¿y la otra?", "b")
    assert "Asistente: son 7" in llm.calls[2]["user"]


def test_a_follow_up_is_never_answered_from_the_saved_ones():
    agent, llm = cached([LOOK, synth(1)] * 3)
    agent.ask("primera", "a")
    agent.ask("¿y ayer?", "a")
    assert not agent.ask("¿y ayer?", "b").cached and len(llm.calls) == 6


def test_if_the_data_change_the_answer_is_not_used(monkeypatch):
    marks = iter(["v1", "v2", "v2"])
    monkeypatch.setattr("telemetry_agent.answers.FINGERPRINT_SECONDS", -1)
    agent, _ = cached([LOOK, synth(1)] * 2, mark=lambda: next(marks, "v2"))
    agent._answers[("v1", "x")] = agent.agent.ask("x", "otra")
    agent._mark = None
    assert agent.saved("x", "a").cached
    assert agent.saved("x", "b") is None


def test_without_a_database_nothing_saved_is_used():
    def broken():
        raise RuntimeError("sin base")

    agent, llm = cached([LOOK, synth(1)] * 2, mark=broken)
    agent.ask("x", "a")
    assert not agent.ask("x", "b").cached


@pytest.mark.parametrize("script", [
    [LOOK, synth(grounded=False, answer="No lo tengo.")],
    [RuntimeError("503")],
])
def test_a_passing_failure_is_not_saved(script):
    agent, _ = cached([*script, LOOK, synth(1)])
    agent.ask("x", "a")
    assert not agent.ask("x", "b").cached


def test_an_answer_with_a_failed_query_is_not_saved():
    def run(a):
        if a.clave == "mal":
            raise ToolError("no")
        return {"dato": 7}

    agent, _ = cached([decide(consultar_dato=[{"clave": "mal"}]), LOOK, synth(1)] + [LOOK, synth(1)], fake_tools(run))
    agent.ask("x", "a")
    assert not agent.ask("x", "b").cached


def test_the_examples_answer_without_quota(tmp_path):
    res = cached([LOOK, synth(1, answer="son 7")])[0].ask("ejemplo", "a")
    path = tmp_path / "e.json"
    path.write_text(json.dumps({"huella": "v1", "respuestas": [{"pregunta": "¿Ejemplo?", "respuesta": res.model_dump(mode="json")}]}))
    assert cached([], examples=path)[0].ask("ejemplo", "a").answer == "son 7"
    old, llm = cached([RuntimeError("429 quota")], examples=path, mark=lambda: "v2")
    assert old.ask("ejemplo", "a").error and len(llm.calls) == 1


def test_the_fingerprint_reads_the_real_database(db_available):
    if not db_available:
        pytest.skip("No hay base cargada.")
    from telemetry_agent.answers import fingerprint

    assert fingerprint() == fingerprint() and len(fingerprint()) == 16


def test_the_examples_are_only_offered_while_they_are_valid(tmp_path):
    res = cached([LOOK, synth(1)])[0].ask("ejemplo", "a")
    path = tmp_path / "e.json"
    path.write_text(json.dumps({"huella": "v1", "respuestas": [{"pregunta": "Ejemplo", "respuesta": res.model_dump(mode="json")}]}))
    assert cached([], examples=path)[0].has_examples()
    assert not cached([], examples=path, mark=lambda: "v2")[0].has_examples() and not cached([])[0].has_examples()


def test_data_that_change_while_answering_do_not_validate_the_old_answer(monkeypatch):
    monkeypatch.setattr("telemetry_agent.answers.FINGERPRINT_SECONDS", -1)
    now = ["v1"]

    def run(a):
        now[0] = "v2"
        return {"dato": 7}

    agent, _ = cached([LOOK, synth(1)] * 2, fake_tools(run), mark=lambda: now[0])
    agent.ask("x", "a")
    assert not agent.ask("x", "b").cached
