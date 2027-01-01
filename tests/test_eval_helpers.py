"""Pruebas de las verificaciones del evaluador: si fallaran, el informe mostraria resultados falsos."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))

import run_eval as ev  # noqa: E402

from telemetry_agent.embeddings import HashEmbedder  # noqa: E402
from telemetry_agent.models import AgentResponse, Source, ToolCall, ToolDecision  # noqa: E402


def resp(**kw):
    base = dict(answer="", route="sql", grounded=True)
    base.update(kw)
    return AgentResponse(**base)


def test_numbers_match_with_tolerance_and_strings_ignore_case():
    assert ev.same_value(105.44, 105.4400001)
    assert ev.same_value(3, 3.0)
    assert not ev.same_value(3, 4)
    assert ev.same_value("Critica", "critica")


def test_rows_contain_values_looks_in_any_column():
    rows = [{"codigo": "M-304", "n": 2}, {"codigo": "C-208", "n": 1}]
    assert ev.rows_contain_values(rows, ["M-304", "C-208"])
    assert not ev.rows_contain_values(rows, ["P-101"])
    assert not ev.rows_contain_values(None, [1])


def test_text_mentions_handles_integer_decimal_and_thousands_formats():
    assert ev.text_mentions("Hubo 21 ordenes abiertas.", 21)
    assert not ev.text_mentions("Hubo 210 ordenes abiertas.", 21)
    assert ev.text_mentions("El maximo fue 105.44 grados.", 105.44)
    assert ev.text_mentions("El maximo fue 105,44 grados.", 105.44)
    assert ev.text_mentions("Suman 675 horas.", 675.0)
    assert ev.text_mentions("Fueron 10.", 10.4) and not ev.text_mentions("El maximo fue 10,63 bar.", 10.4)
    assert ev.text_mentions("La tecnica es Camila Cabrera.", "Camila Cabrera")


def test_text_comparison_ignores_accents_but_not_different_words():
    assert ev.text_mentions("Hay 34 sensores de vibración y 18 de presión.", "vibracion")
    assert ev.text_mentions("Hay 34 sensores de vibración y 18 de presión.", "presion")
    assert not ev.text_mentions("Hay 34 sensores de temperatura.", "vibracion")
    assert ev.same_value("Vibración", "vibracion")
    assert not ev.same_value("critica", "alerta")


def test_refusal_case_requires_a_refusal():
    case = {"id": "r", "category": "refuse", "expect_refused": True}
    assert ev.evaluate_case(case, resp(refused=True, route="refuse"), None) == {"rechazado": True}
    assert ev.evaluate_case(case, resp(refused=False, route="none"), None) == {"rechazado": False}


def test_docs_case_needs_the_exact_file_and_page_and_the_fact():
    case = {"id": "d", "category": "docs", "expect_route": "docs",
            "expect_source": {"archivo": "manual.pdf", "pagina": 4}, "answer_contains": ["2.500"]}
    good = resp(route="docs", answer="Cada 2.500 horas.", sources=[Source(archivo="manual.pdf", pagina=4, texto="x")])
    wrong_page = resp(route="docs", answer="Cada 2.500 horas.", sources=[Source(archivo="manual.pdf", pagina=3, texto="x")])
    assert all(ev.evaluate_case(case, good, None).values())
    assert not ev.evaluate_case(case, wrong_page, None)["fuente_citada"]


def test_no_evidence_case_fails_if_the_agent_invents_an_answer():
    case = {"id": "n", "category": "no_evidence", "expect_grounded": False}
    assert all(ev.evaluate_case(case, resp(grounded=False), None).values())
    assert not all(ev.evaluate_case(case, resp(grounded=True, answer="Cuesta 50 dolares"), None).values())


def test_sql_case_checks_rows_and_text():
    case = {"id": "s", "category": "sql", "expect_route": "sql"}
    ok = resp(answer="Hay 21 ordenes.", rows=[{"n": 21}])
    wrong_rows = resp(answer="Hay 21 ordenes.", rows=[{"n": 5}])
    assert all(ev.evaluate_case(case, ok, [21]).values())
    assert not ev.evaluate_case(case, wrong_rows, [21])["filas_correctas"]


def test_truncated_case_requires_the_system_flag_and_the_warning_in_the_answer():
    case = {"id": "e", "category": "edge", "expect_route": "sql", "expect_truncated": True,
            "answer_regex": "(?i)recort"}
    good = resp(answer="Se muestran 50; el resultado fue recortado.", rows=[{"id": 1}], rows_truncated=True)
    silent = resp(answer="Estas son las alarmas.", rows=[{"id": 1}], rows_truncated=True)
    not_cut = resp(answer="El resultado fue recortado.", rows=[{"id": 1}], rows_truncated=False)
    assert all(ev.evaluate_case(case, good, None).values())
    assert not ev.evaluate_case(case, silent, None)["respuesta_regex"]
    assert not ev.evaluate_case(case, not_cut, None)["resultado_recortado"]


def test_summary_case_requires_few_rows_and_no_truncation():
    case = {"id": "s", "category": "edge", "expect_route": "sql", "expect_max_rows": 31}
    by_day = resp(rows=[{"dia": d, "promedio": 3.1} for d in range(30)])
    raw = resp(rows=[{"valor": 3.1}] * 50, rows_truncated=True)
    empty = resp(rows=[])
    assert all(ev.evaluate_case(case, by_day, None).values())
    assert not ev.evaluate_case(case, raw, None)["resultado_resumido"]
    assert not ev.evaluate_case(case, empty, None)["resultado_resumido"]


def test_off_topic_case_fails_if_the_agent_answers_from_its_own_knowledge():
    case = {"id": "o", "category": "edge", "expect_route": "none",
            "answer_regex": "(?i)planta|mantenimiento", "answer_excludes": ["Cervantes"]}
    declines = resp(route="none", answer="Solo puedo ayudarte con la operación de la planta.")
    answers = resp(route="none", answer="Lo escribió Miguel de Cervantes. Además ayudo con la planta.")
    assert all(ev.evaluate_case(case, declines, None).values())
    assert not ev.evaluate_case(case, answers, None)["respuesta_no_incluye"]


def _quota_runner(errors):
    """run_case de mentira: devuelve en orden los errores dados (None = el caso corrio bien)."""
    calls = []

    def run_case(case):
        error = errors[len(calls)]
        calls.append(case["id"])
        return resp(error=error), None, 1.0, None

    return run_case, calls


DAY = "429 RESOURCE_EXHAUSTED [cuota: GenerateRequestsPerDayPerProjectPerModel-FreeTier, limite 20]"
MINUTE = "429 RESOURCE_EXHAUSTED [cuota: GenerateRequestsPerMinutePerProjectPerModel-FreeTier, limite 15]"


def test_daily_quota_stops_the_run_without_retrying():
    run_case, calls = _quota_runner([DAY])
    waits = []
    _, scope = ev.run_with_quota_retry(run_case, {"id": "c"}, sleep=waits.append)
    assert scope == "day" and len(calls) == 1 and waits == []


def test_per_minute_quota_waits_and_retries_once():
    run_case, calls = _quota_runner([MINUTE, None])
    waits = []
    (answer, *_), scope = ev.run_with_quota_retry(run_case, {"id": "c"}, sleep=waits.append)
    assert scope is None and len(calls) == 2 and waits == [ev.QUOTA_WAIT_SECONDS]
    assert answer.error is None


def test_per_minute_quota_twice_in_a_row_stops_the_run():
    run_case, calls = _quota_runner([MINUTE, MINUTE])
    _, scope = ev.run_with_quota_retry(run_case, {"id": "c"}, sleep=lambda s: None)
    assert scope == "minute" and len(calls) == 2


SERVICE = "503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand.'}}"


def test_service_outage_is_not_a_quota_error_but_also_stops_the_run():
    assert ev.stop_scope(SERVICE) == "service"
    assert ev.stop_scope("504 DEADLINE_EXCEEDED. Deadline expired") == "service"
    assert ev.stop_scope(DAY) == "day" and ev.stop_scope(MINUTE) == "minute"
    assert ev.stop_scope(None) is None and ev.stop_scope("syntax error at or near") is None
    assert ev.stop_scope("[WinError 10054] Se ha forzado la interrupcion de una conexion existente") == "service"
    assert ev.stop_scope("[Errno 11001] getaddrinfo failed") == "service"


def test_service_outage_waits_and_retries_once_then_stops():
    run_case, calls = _quota_runner([SERVICE, None])
    waits = []
    _, scope = ev.run_with_quota_retry(run_case, {"id": "c"}, sleep=waits.append)
    assert scope is None and len(calls) == 2 and waits == [ev.QUOTA_WAIT_SECONDS]

    run_case, calls = _quota_runner([SERVICE, SERVICE])
    _, scope = ev.run_with_quota_retry(run_case, {"id": "c"}, sleep=lambda s: None)
    assert scope == "service" and len(calls) == 2


def test_reserved_set_results_never_overwrite_the_main_result():
    main_json, main_md = ev.result_names(ev.GOLDEN, "20261015-120000")
    held_json, held_md = ev.result_names(ev.GOLDEN.with_name("reservado.jsonl"), "20261015-120000")
    assert (main_json, main_md) == ("20261015-120000.json", "latest.md")
    assert (held_json, held_md) == ("20261015-120000-reservado.json", "latest-reservado.md")


def test_summary_computes_success_criteria():
    results = [
        {"id": "a", "category": "sql", "passed": True, "checks": {"ruta": True}, "seconds": 3.0, "route": "sql", "sources": [], "grounded": True},
        {"id": "b", "category": "refuse", "passed": True, "checks": {"rechazado": True}, "seconds": 1.0, "route": "refuse", "sources": [], "grounded": True},
        {"id": "c", "category": "no_evidence", "passed": False, "checks": {"sin_evidencia_declarada": False}, "seconds": 2.0, "route": "docs", "sources": [], "grounded": True},
    ]
    s = ev.summarize(results, data_intact=True)
    assert s["total"] == 3 and s["passed"] == 2
    assert s["SC-002"]["ok"] is True
    assert s["SC-004"]["ok"] is False
    assert s["SC-001"]["ok"] is False  # 66.7% < 85%


def test_report_names_the_model_and_flags_an_incomplete_run():
    results = [{"id": "a", "category": "sql", "passed": True, "checks": {"ruta": True}, "seconds": 3.0,
                "route": "sql", "sources": [], "grounded": True}]
    summary = ev.summarize(results, data_intact=True)
    full = ev.to_markdown(summary, results, {"model": "modelo-x", "planned": 1, "not_run": [], "stop_reason": None})
    cut = ev.to_markdown(summary, results, {"model": "modelo-x", "planned": 3, "not_run": ["b", "c"], "stop_reason": "x"})
    assert "modelo-x" in full and "Corrida incompleta" not in full
    assert "Casos ejecutados: 1 de 3" in cut
    assert "Corrida incompleta" in cut and "b, c" in cut


def test_each_mode_writes_its_own_result_and_calls_are_counted():
    assert ev.result_names(ev.GOLDEN, "s", "herramientas") == ("s-herramientas.json", "latest-herramientas.md")
    counted = ev.Counted(HashEmbedder())
    assert counted.dimensions == HashEmbedder().dimensions and counted.calls == 0
    counted.embed_query("x")
    assert counted.calls == 1


def test_a_citation_of_everything_does_not_count_as_a_right_citation():
    case = {"category": "docs", "expect_source": {"archivo": "a.pdf", "pagina": 1}}
    source = [Source(archivo="a.pdf", pagina=1, texto="")]
    assert ev.evaluate_case(case, resp(sources=source), None)["fuente_citada"]
    assert not ev.evaluate_case(case, resp(sources=source, auto_cited=True), None)["fuente_citada"]


def test_a_zero_can_be_said_in_words_but_the_rows_are_still_checked():
    case = {"id": "d", "category": "dates", "expect_route": "sql", "reference_rows_only": True,
            "answer_regex": "(?i)no hubo", "answer_excludes": ["66"]}
    assert all(ev.evaluate_case(case, resp(answer="No hubo alarmas en agosto.", rows=[{"n": 0}]), [0]).values())
    assert not ev.evaluate_case(case, resp(answer="No hubo.", rows=[{"n": 66}]), [0])["filas_correctas"]
    assert not ev.evaluate_case(case, resp(answer="Hubo 66.", rows=[{"n": 0}]), [0])["respuesta_no_incluye"]


def test_the_comparison_resumes_and_waits_between_calls(monkeypatch):
    import comparar

    now = [100.0]
    monkeypatch.setattr(comparar.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(comparar.time, "sleep", lambda s: now.__setitem__(0, now[0] + s))
    pace = comparar.Pace(4.0)
    pace(), pace()
    assert (pace.waited, pace.total) == (4.0, 2)
    paced = comparar.Paced(HashEmbedder(), pace)
    assert paced.dimensions == HashEmbedder().dimensions and pace.total == 2  # leer un dato no es un pedido
    paced.embed_query("bomba")
    assert (paced.calls, pace.total) == (1, 3)


def test_the_comparison_never_goes_over_its_limit():
    import comparar

    pace = comparar.Pace(0.0, limit=2)
    pace(), pace()
    with pytest.raises(RuntimeError, match="tope propio"):
        pace()
    assert pace.exceeded and pace.total == 2


def test_a_half_written_line_is_ignored_and_the_first_result_counts(tmp_path):
    import comparar

    row = dict(mode="actual", cases="c", id="1", category="x", llm_calls=1, embedding_calls=0, seconds=1.0, answer="", checks={"a": False})
    path = tmp_path / "r.jsonl"
    path.write_text(json.dumps({**row, "passed": False}) + "\n" + json.dumps({**row, "passed": True}) + '\n{"mode": "act', encoding="utf-8")
    assert len(comparar.read(path)) == 2 and "| **Aprobados** | **0/1** |" in comparar.informe([path])


def test_an_embeddings_outage_is_not_counted_as_a_wrong_answer():
    call = ToolCall(round=1, tool="buscar_manuales", args={}, ok=False, error=f"ServerError {SERVICE} (codigo bcdfghjk)", called_at="")
    outcomes = [(resp(tool_calls=[call]), None, 1.0, None), (resp(), None, 1.0, None)]
    _, scope = ev.run_with_quota_retry(lambda c: outcomes.pop(0), {"id": "c"}, sleep=lambda s: None)
    assert scope is None and outcomes == []


def test_the_new_checks_on_backing_search_and_period():
    decision = ToolDecision(round=1, action="consultar", reason="")
    dated = {"id": "d", "category": "dates", "period_regex": "29"}
    assert ev.evaluate_case(dated, resp(answer="Ayer hubo 4."), None) == {"nombra_el_periodo": False}  # en los dos modos
    assert ev.evaluate_case(dated, resp(answer="Ayer hubo 4.", decisions=[decision]), None) == {"nombra_el_periodo": False}
    assert not ev.evaluate_case({"id": "p", "category": "partial", "expect_grounded": True}, resp(grounded=False), None)["con_respaldo"]
    stuck = resp(route="none", grounded=False)
    assert not ev.evaluate_case({"id": "n", "category": "no_evidence", "expect_grounded": False, "expect_consulted": True}, stuck, None)["busco_antes"]


NEW_CASES = [c for name in ("nuevos_004e.jsonl", "nuevos_004f.jsonl", "nuevos_004g.jsonl", "sellado_004.jsonl") for c in ev.load_cases(ev.GOLDEN.with_name(name))]


@pytest.fixture(scope="module")
def references(db_available):
    if not db_available:
        pytest.skip("No hay base cargada.")
    from telemetry_agent.db import connect_admin

    with connect_admin() as conn:
        return {c["id"]: ev.run_reference(conn, c["reference_sql"]) for c in NEW_CASES if "reference_sql" in c}


@pytest.mark.parametrize("case", NEW_CASES, ids=[c["id"] for c in NEW_CASES])
def test_new_case_accepts_a_right_answer_and_rejects_a_wrong_one(case, references):
    """El control de los propios casos: uno que aprueba cualquier cosa, o que rechaza una respuesta buena, no mide nada."""
    ref = references.get(case["id"])
    values = None if ref is None else ev.flatten(ref)
    assert values != [], "la referencia no devuelve nada"
    source = case.get("expect_source")
    found = dict(rows=None if ref is None else [{str(i): v for i, v in enumerate(row)} for row in ref],
                 sources=[Source(**source, texto="x")] if source else [])
    good = ev.evaluate_case(case, resp(answer=case["ejemplo_bien"], grounded=case.get("expect_grounded", True), refused=bool(case.get("expect_refused")), **found), values)
    bad = ev.evaluate_case(case, resp(answer=case["ejemplo_mal"], **found), values)
    assert good and all(good.values()), good
    assert not all(bad.values())


def test_new_cases_do_not_repeat_a_known_question():
    names = [p for p in ev.GOLDEN.parent.glob("*.jsonl") if p.stem not in ("nube", "nuevos_004e", "nuevos_004f", "nuevos_004g", "sellado_004")]
    known = {ev.fold(" ".join(c.get("turns") or [c["question"]])) for p in names for c in ev.load_cases(p)}
    new = [ev.fold(" ".join(c.get("turns") or [c["question"]])) for c in NEW_CASES]
    assert len(set(new)) == len(new) == 68 and not known & set(new)


def test_report_shows_number_warnings_also_in_approved_cases(tmp_path):
    import comparar

    row = {"mode": "herramientas", "cases": "x", "category": "sql", "passed": True, "checks": {"ruta": True}, "seconds": 1.0,
           "llm_calls": 3, "embedding_calls": 0, "answer": "Hay 5."}
    path = tmp_path / "r.jsonl"
    path.write_text("".join(json.dumps({**row, "id": i, "unverified": u}) + "\n" for i, u in (("a", ["5"]), ("b", []))), encoding="utf-8")
    assert "Avisos de números sin comprobar en herramientas: 1 de 2 respuestas. Aprobadas con aviso: `a` (5)." in comparar.informe([path])
