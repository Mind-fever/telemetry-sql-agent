"""Un error tecnico muestra un codigo; el detalle queda en el registro con ese mismo codigo (P-06)."""

from __future__ import annotations

import logging
import re

import psycopg
import pytest

from telemetry_agent.embeddings import HashEmbedder
from telemetry_agent.errors import ConfigError, quota_scope, report, service_mark
from telemetry_agent.graph import Agent
from telemetry_agent.llm import FakeLLM
from test_tools import DATO, ask, decide, fake_tools, synth

SECRET = "connection to server at 'db.interno.example' failed: user 'agent_ro' password 'x1y2'"


def test_the_code_links_the_message_with_the_log(caplog):
    with caplog.at_level(logging.ERROR):
        text, quota = report(psycopg.OperationalError(SECRET))
    code = re.search(r"codigo ([a-z]{8})", text).group(1)
    assert not quota and "interno" not in text and "agent_ro" not in text
    assert code in caplog.text and "db.interno.example" in caplog.text


@pytest.mark.parametrize("res", [
    lambda: ask([psycopg.OperationalError(SECRET)])[0],
    lambda: ask([decide(consultar_dato=[DATO]), psycopg.OperationalError(SECRET)])[0],
    lambda: Agent(FakeLLM([psycopg.OperationalError(SECRET)]), HashEmbedder(768)).ask("¿?"),
])
def test_nothing_of_the_connection_reaches_the_user(res):
    dump = res().model_dump_json()
    assert "interno" not in dump and "agent_ro" not in dump and "codigo" in dump


def test_a_tool_that_breaks_does_not_leak_it_either():
    def run(a):
        raise RuntimeError(SECRET)

    res, llm = ask([decide(consultar_dato=[DATO])] * 3, fake_tools(run))
    assert "interno" not in res.model_dump_json() and "interno" not in llm.calls[1]["user"]


def test_what_the_user_can_fix_or_wait_is_said():
    assert "Falta GEMINI_API_KEY" in report(ConfigError("Falta GEMINI_API_KEY"))[0]
    assert "503" in report(RuntimeError("503 UNAVAILABLE en 10.0.0.7"))[0]
    text, quota = report(RuntimeError("429 {'quotaId': 'GenerateRequestsPerDayPerProject', 'quotaValue': '500'}"))
    assert quota and quota_scope(text) == "day" and "limite 500" in text


def test_the_synthesis_is_still_used_after_an_error_is_corrected():
    assert ask([ValueError("mal"), decide(consultar_dato=[DATO]), synth(1)])[0].grounded


def test_the_code_and_other_numbers_do_not_look_like_a_service_error():
    assert all(quota_scope(report(KeyError("x"))[0]) is None and service_mark(report(KeyError("x"))[0]) is None for _ in range(200))
    assert service_mark("fila 1503 no existe") is None and quota_scope("id 14290") is None


def test_the_evaluation_sees_a_failure_of_the_second_draft(monkeypatch):
    from test_eval_helpers import ev

    call = decide(consultar_dato=[DATO])
    down = ask([call, synth(1, answer="son 41"), RuntimeError("503 UNAVAILABLE")])[0]
    assert down.error is None and "503" in down.retry_error
    good = ask([call, synth(1, answer="son 7")])[0]
    outcomes = iter([(down, None, 1.0, None), (good, None, 1.0, None)])
    outcome, scope = ev.run_with_quota_retry(lambda c: next(outcomes), {"id": "x"}, sleep=lambda s: None)
    assert outcome[0] is good and scope is None
