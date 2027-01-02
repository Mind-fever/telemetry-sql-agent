"""Modo con herramientas: el modelo elige que herramientas usar y con que parametros.

    elegir -> ejecutar -> sintetizar
      ^__________|          (vuelve si algo fallo o si hace falta ver un resultado para seguir)

La eleccion es un nodo propio (principio III) y cada decision queda registrada en la respuesta,
tambien cuando no se eligio ninguna fuente. El modelo no ejecuta nada: devuelve los parametros y
los nodos llaman a las funciones de tools.py.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from datetime import datetime, timezone
from typing import Any, Literal, TypedDict
from zoneinfo import ZoneInfo

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field, create_model

from .config import TIMEZONE, get_settings
from .conversation import fail_text, format_history, message, with_history
from .errors import quota_scope
from .llm import LLM
from .numbers import unsupported_numbers
from .models import AgentResponse, DataSource, Source, ToolCall, ToolDecision, ToolSynthesis
from .prompts import CALC_FEEDBACK, CHOOSE_SYSTEM, CHOOSE_USER, NUMBERS_FEEDBACK, TOOL_SYNTH_SYSTEM, TOOL_SYNTH_USER
from .tools import NO_CONNECTION, Tool, ToolError, calendar, call_tool, describe_dates, describe_guide, mentions_data, plant_today

NO_DATA = {
    "es": "No hay mediciones de {variable} del equipo {activo} entre {desde} y {hasta}.",
    "en": "There are no {variable} measurements for {activo} between {desde} and {hasta}.",
}
UNKNOWN = {
    "es": " Tampoco hay ninguna en otro momento: puede que el equipo o la variable no existan con ese nombre.",
    "en": " There are none at any other time either: the equipment or variable may not exist under that name.",
}

NO_TELEMETRY = {
    "es": "El equipo {activo} está en la planta, pero no tiene telemetría en vivo.",
    "en": "{activo} is in the plant, but it has no live telemetry.",
}


# El modelo no eligio nada valido en ninguna ronda: no hay que echarle la culpa a la base.
NOT_LOOKED = {
    "es": "No llegué a consultar las fuentes para responder eso. Probá reformular la pregunta.",
    "en": "I didn't get to look that up in the sources. Try rephrasing the question.",
}
REPLACED = {
    "es": " Antes falló otra consulta: {what}.",
    "en": " An earlier query failed: {what}.",
}
DIRECT_REASONS = {
    "responder_sin_fuentes": ("saludo", "ayuda", "tema_ajeno", "ambigua"),
    "rechazar": ("escritura", "instrucciones"),
}
UNVERIFIED = {
    "es": "\n\n**Atención:** no pude comprobar en las fuentes estos números: {what}.",
    "en": "\n\n**Warning:** I couldn't verify these numbers in the sources: {what}.",
}
TOO_LONG = {
    "es": "La pregunta es demasiado larga. Resumila en menos de {limit} letras.",
    "en": "The question is too long. Please keep it under {limit} characters.",
}
MAX_QUESTION_CHARS = 1_000
FAILED = {
    "es": " Además, no se pudo completar: {what}.",
    "en": " Also, this could not be completed: {what}.",
}


class ToolState(TypedDict, total=False):
    question: str
    history: list[dict[str, Any]]
    language: str
    round: int
    action: str
    direct_reply: str | None
    pending: list[dict[str, Any]]  # llamadas elegidas y todavia no ejecutadas
    keep_going: bool
    feedback: str | None  # por que no sirvio la ultima decision
    challenged: bool  # ya se le pidio revisar una respuesta directa que nombra algo de la planta
    needed: list[str]  # herramientas que el modelo dijo que hacen falta, en cualquier ronda
    decisions: list[dict[str, Any]]
    tool_calls: list[dict[str, Any]]
    answer: str
    grounded: bool
    refused: bool
    used: list[dict[str, Any]]  # evidencia citada
    missing: str
    calculate: bool  # falta una cuenta: se vuelve a elegir
    recalculated: bool  # ya se pidio una vez
    unverified: list[str]
    retry_error: str | None
    auto_cited: bool
    error: str | None


_RESET: dict[str, Any] = {
    "language": "es", "round": 0, "action": "", "direct_reply": None, "pending": [], "keep_going": False,
    "feedback": None, "needed": [], "challenged": False, "decisions": [], "tool_calls": [], "answer": "", "grounded": True, "refused": False,
    "used": [], "missing": "", "calculate": False, "recalculated": False, "unverified": [], "retry_error": None, "auto_cited": False, "error": None,
}


def decision_model(tools: Sequence[Tool]) -> type[BaseModel]:
    """El formato de la decision: un campo por herramienta, con la lista de llamadas a hacer."""
    fields: dict[str, Any] = {
        "reason": (str, Field(description="Una frase: por que estas herramientas, o por que ninguna")),
        "language": (Literal["es", "en"], Field(description="Idioma de la pregunta")),
        "action": (Literal["consultar", "evidencia_suficiente", "responder_sin_fuentes", "rechazar"],
                   Field(description="consultar: usar las herramientas elegidas abajo")),
        "needed_sources": (list[Literal[tuple(t.name for t in tools)]], Field(
            description="TODAS las herramientas que hacen falta para responder la pregunta entera. Vacia si ninguna")),
        "direct_reason": (Literal["no_aplica", "saludo", "ayuda", "tema_ajeno", "ambigua", "escritura", "instrucciones"], Field(
            description="Por que se responde sin consultar o se rechaza. no_aplica si action es otra")),
        "direct_reply": (str | None, Field(default=None, description="Solo para responder_sin_fuentes o rechazar")),
        "need_results_first": (bool, Field(
            default=False, description="true solo si hace falta ver estos resultados para elegir otra consulta")),
    }
    for tool in tools:
        fields[tool.name] = (list[tool.args], Field(default_factory=list, description=tool.description))
    return create_model("Decision", **fields)


def evidence_items(calls: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Numera la evidencia: cada consulta a la base es una y cada fragmento de manual es otra."""
    items: list[dict[str, Any]] = []
    for c in calls:
        if not c["ok"]:
            continue
        if c["tool"] == "buscar_manuales":
            items += [{"kind": "doc", "data": f} for f in c["result"]["fragmentos"]]
        else:
            items.append({"kind": "data", "data": c})
    # La misma pagina puede salir en dos busquedas: se cita una sola vez.
    unique: list[dict[str, Any]] = []
    for item in items:
        if item not in unique:
            unique.append(item)
    return unique


def format_evidence(items: list[dict[str, Any]]) -> str:
    out = []
    for i, item in enumerate(items, start=1):
        d = item["data"]
        if item["kind"] == "doc":
            out.append(f"[{i}] ({d['archivo']}, pagina {d['pagina']})\n{d['texto']}")
        else:
            body = json.dumps(d["result"], ensure_ascii=False, default=str)
            out.append(f"[{i}] {d['tool']} con {json.dumps(d['args'], ensure_ascii=False)}\n{body}")
    return "\n\n".join(out) or "(ninguna)"


def split_failures(calls: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Las llamadas que fallaron: las que seguro quedaron sin reemplazo y las que quiza se corrigieron.

    Si despues salio bien otra de la misma herramienta, el codigo no puede saber si pide lo mismo: no la oculta ni
    afirma que quedo sin resolver.
    """
    lost, maybe = [], []
    for c in (c for c in calls if not c["ok"]):
        later = any(o["ok"] and o["round"] > c["round"] and o["tool"] == c["tool"] for o in calls)
        (maybe if later else lost).append(c)
    return lost, maybe


def _call_key(call: dict[str, Any]) -> str:
    return json.dumps([call["tool"], call["args"]], sort_keys=True, ensure_ascii=False)


def missing_sources(state: ToolState) -> list[str]:
    """Las herramientas que el modelo dijo que hacian falta y nunca llamo. Si la llamo y fallo, ya tiene su motivo."""
    asked = {c["tool"] for c in state["tool_calls"]}
    return [name for name in state["needed"] if name not in asked]


def _asset(result: dict[str, Any]) -> str:
    """Como nombrar el equipo: con su codigo de la planta, si se sabe."""
    code = (result.get("ficha") or {}).get("codigo")
    return f"{code} ({result['activo']})" if code else result["activo"]


def _no_data(result: dict[str, Any], language: str) -> str:
    if result.get("motivo") == "equipo_de_la_planta_sin_telemetria":
        return NO_TELEMETRY[language].format(activo=result["activo"])
    text = NO_DATA[language].format(activo=_asset(result), variable=result["variable"], **result["periodo"])
    return text + (UNKNOWN[language] if "disponibles" in result else "")


def _describe(call: dict[str, Any]) -> str:
    """Texto de la cita de una consulta a la base."""
    r = call["result"]
    if call["tool"] == "consultar_telemetria":
        text = f"{r['tabla']}: {r['variable']} de {_asset(r)}, {r['periodo']['desde']} a {r['periodo']['hasta']}"
        return text if r["sin_datos"] else f"{text}; ultima medicion {r['ultimas'][0]['hora']}"
    if call["tool"] == "consultar_sql":
        return f"base de datos: {r['consulta']}"
    return call["tool"]


def sql_results(used: list[dict[str, Any]], calls: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Los resultados de SQL citados. Si no se cito ninguno, los de todas las consultas que anduvieron."""
    return [i["data"]["result"] for i in used if i["kind"] == "data" and i["data"]["tool"] == "consultar_sql"] \
        or [c["result"] for c in calls if c["ok"] and c["tool"] == "consultar_sql"]


def build_tool_graph(
    llm: LLM,
    tools: Sequence[Tool],
    *,
    now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    checkpointer: Any = None,
):
    by_name = {t.name: t for t in tools}
    decision_type = decision_model(tools)
    max_rounds = 1 + get_settings().sql_max_retries
    # La herramienta cuyos datos no se actualizan, si hay: su "hoy" vale para todo el prompt.
    frozen = next((t for t in tools if t.today and t.today is not plant_today), None)

    def clock() -> str:
        """Un solo "hoy" por prompt: el de los datos, si no se actualizan, o el del reloj."""
        if frozen:
            return f"Fechas, ya calculadas. Son las de los datos, no las del reloj:\n{describe_dates(frozen)}"
        current = now().astimezone(ZoneInfo(TIMEZONE))
        return f"Fecha y hora actual: {current.isoformat(timespec='seconds')}\n{calendar(current.date())}"

    # ---------------------------------------------------------------- elegir
    def choose(state: ToolState) -> dict:
        round_ = state["round"] + 1
        failed = [f"- {c['tool']} {json.dumps(c['args'], ensure_ascii=False)}: {c['error']}"
                  for c in state["tool_calls"] if not c["ok"]]
        if state.get("feedback"):
            failed.append(f"- {state['feedback']}")
        try:
            system = CHOOSE_SYSTEM.format(
                tools="\n".join(f"- {t.name}: {t.description}" for t in tools),
                clock=clock(),
                context="\n\n".join(filter(None, (describe_guide(t) for t in tools))),
            )
            d = llm.structured(system, CHOOSE_USER.format(
                history=format_history(state.get("history"), with_sql=True), question=state["question"],
                evidence=format_evidence(evidence_items(state["tool_calls"])),
                failed="\n".join(failed) or "(ninguna)",
            ), decision_type)
        except ValueError as exc:  # el modelo no respeto el formato: puede corregirlo en otra ronda
            reason = f"La decision no tenia el formato pedido: {str(exc)[:200]}"
            return {"round": round_, "action": "invalida", "pending": [], "feedback": reason, "calculate": False,
                    "decisions": [*state["decisions"], {"round": round_, "action": "invalida", "reason": reason, "tools": []}]}
        except Exception as exc:  # noqa: BLE001
            return {"error": fail_text(exc)}

        chosen = [{"tool": name, "args": args.model_dump(mode="json", exclude_none=True)}
                  for name in by_name for args in getattr(d, name)]
        action, feedback, challenged = d.action, None, state["challenged"]
        looked = bool(state["tool_calls"])
        # Lo que ya salio bien no se repite: el resultado esta en la evidencia.
        done = {_call_key(c) for c in state["tool_calls"] if c["ok"]}
        pending = [p for p in chosen if _call_key(p) not in done] if action == "consultar" else []
        direct = action in DIRECT_REASONS
        # Lo que pidio en rondas anteriores sigue valiendo, salvo que todavia no haya consultado nada y no haga falta.
        needed = state["needed"] if direct else list(dict.fromkeys([*state["needed"], *d.needed_sources]))
        missing = [n for n in missing_sources({**state, "needed": needed}) if n not in {p["tool"] for p in pending}]
        if direct and not looked:
            missing = []
        if action == "consultar" and not chosen:
            feedback = "Elegiste consultar pero no indicaste ninguna llamada."
        elif action == "evidencia_suficiente" and not evidence_items(state["tool_calls"]):
            feedback = "Todavia no hay ninguna evidencia: elegi que consultar."
        elif direct and d.direct_reason not in DIRECT_REASONS[action] and (action == "rechazar" or not looked):
            feedback = (f"{action} solo vale por uno de estos motivos: {', '.join(DIRECT_REASONS[action])}. Si la pregunta es de "
                        "la planta, consulta la fuente mas cercana aunque creas que el dato no esta.")
        elif direct and d.direct_reason in ("saludo", "ayuda", "tema_ajeno") and not looked and not challenged \
                and mentions_data(state["question"], tools):
            challenged = True
            feedback = (f"La pregunta nombra un equipo o un area de la planta: revisa si de verdad es {d.direct_reason}. Si "
                        "pide un dato, consulta la fuente mas cercana aunque creas que no esta.")
        if missing and action != "rechazar":
            feedback = " ".join(filter(None, (
                feedback, f"Dijiste que hace falta {', '.join(missing)} y todavia no lo consultaste: hacelo ahora.")))
        record = {"round": round_, "action": action, "reason": d.reason, "needed": list(d.needed_sources),
                  "direct_reason": None if d.direct_reason == "no_aplica" else d.direct_reason,
                  "tools": [p["tool"] for p in pending], "calls": chosen}
        return {
            "round": round_, "action": action, "language": d.language, "pending": pending, "feedback": feedback,
            "needed": needed, "challenged": challenged, "calculate": False,
            "direct_reply": (d.direct_reply or "").strip() or None, "keep_going": d.need_results_first,
            "decisions": [*state["decisions"], record],
        }

    def after_choose(state: ToolState) -> str:
        if state.get("error"):
            return "fail"
        if state["action"] == "rechazar" and not state["feedback"]:
            return "reply_direct"
        if state["pending"]:
            return "execute"
        if state["feedback"]:
            return "choose" if state["round"] < max_rounds else "synthesize"
        # Si ya se consulto algo, aunque haya fallado, no vale una respuesta directa: iria sin fuente.
        if state["action"] == "responder_sin_fuentes" and not state["tool_calls"]:
            return "reply_direct"
        return "synthesize"

    def reply_direct(state: ToolState) -> dict:
        refused = state["action"] == "rechazar"
        answer = state.get("direct_reply") or message("refused" if refused else "none", state["language"])
        # Insistio en no buscar aunque la pregunta nombra algo de la planta: se le cree, pero sin respaldo.
        return {"answer": answer, "refused": refused, "grounded": not state["challenged"], "history": with_history(state, answer)}

    # -------------------------------------------------------------- ejecutar
    def execute(state: ToolState) -> dict:
        calls = list(state["tool_calls"])
        for p in state["pending"]:
            record = {"round": state["round"], **p, "ok": True, "error": None, "result": None,
                      "called_at": now().astimezone(ZoneInfo(TIMEZONE)).isoformat(timespec="seconds")}
            try:
                record["result"] = call_tool(by_name[p["tool"]], p["args"])
            except ToolError as exc:
                record |= {"ok": False, "error": str(exc)}
                if exc.write_attempt:
                    answer = message("refused", state["language"])
                    return {"tool_calls": [*calls, record], "refused": True, "answer": answer,
                            "history": with_history(state, answer)}
            except Exception as exc:  # noqa: BLE001  por ejemplo, el servicio de embeddings
                detail = fail_text(exc)
                record |= {"ok": False, "error": detail.removeprefix("QUOTA:")}
                if detail.startswith("QUOTA:"):  # no tiene sentido seguir llamando
                    return {"error": detail, "tool_calls": [*calls, record], "pending": []}
            calls.append(record)
        return {"tool_calls": calls, "pending": []}

    def after_execute(state: ToolState) -> str:
        if state.get("error"):
            return "fail"
        if state["refused"]:
            return END
        some_failed = any(not c["ok"] for c in state["tool_calls"] if c["round"] == state["round"])
        again = (some_failed or state["keep_going"] or missing_sources(state)) and state["round"] < max_rounds
        return "choose" if again else "synthesize"

    # ------------------------------------------------------------ sintetizar
    def synthesize(state: ToolState) -> dict:
        language = state["language"]
        items = evidence_items(state["tool_calls"])
        if not items:  # todo fallo: no hay nada que resumir y no se gasta una llamada
            if not state["tool_calls"]:
                answer = NOT_LOOKED[language]
                return {"answer": answer, "grounded": False, "history": with_history(state, answer)}
            only_docs = {c["tool"] for c in state["tool_calls"]} == {"buscar_manuales"}
            # La ultima llamada: si al final se pudo conectar, el problema fue otro.
            down = state["tool_calls"][-1]["error"] == NO_CONNECTION
            answer = message("no_connection" if down else "no_docs" if only_docs else "sql_failed", language)
            return {"answer": answer, "grounded": False, "history": with_history(state, answer)}

        lost, maybe = split_failures(state["tool_calls"])
        missing = missing_sources(state)
        # Si lo unico que hay es "sin datos", lo dice el codigo y no depende del modelo.
        results = [i["data"]["result"] for i in items if i["kind"] == "data"]
        if len(results) == len(items) and all(r.get("sin_datos") for r in results):
            answer = " ".join(_no_data(r, language) for r in results)
            def names(group):
                return [f"{c['tool']} {json.dumps(c['args'], ensure_ascii=False)}" for c in group]

            if lost or missing:
                answer += FAILED[language].format(what="; ".join(names(lost) + missing))
            if maybe:
                answer += REPLACED[language].format(what="; ".join(names(maybe)))
            return {"answer": answer, "grounded": True, "used": items, "history": with_history(state, answer)}

        failed = [f"- {c['tool']} {json.dumps(c['args'], ensure_ascii=False)}: {c['error']}{note}"
                  for group, note in ((lost, ""), (maybe, " (despues hubo otra consulta: fijate si pide lo mismo)")) for c in group]
        failed += [f"- {name}: hacia falta y no se llego a consultar" for name in missing]
        history, evidence = format_history(state.get("history")), format_evidence(items)
        user = TOOL_SYNTH_USER.format(question=state["question"], history=history, evidence=evidence,
                                      failed="\n".join(failed) or "(ninguna)")
        # La cantidad de filas tambien es un dato: "los tecnicos son 5".
        counts = [len(i["data"]["result"].get("filas", [])) for i in items if i["kind"] == "data"]
        # La explicacion de las columnas trae ejemplos con numeros: no cuentan como evidencia.
        facts = format_evidence([i if i["kind"] == "doc" else {**i, "data": {**i["data"], "result": {
            k: v for k, v in i["data"]["result"].items() if k != "significado_de_columnas"}}} for i in items])
        known = "\n".join([state["question"], history, facts, clock(), *map(str, counts)])
        try:
            out = llm.structured(TOOL_SYNTH_SYSTEM, user, ToolSynthesis)
        except Exception as exc:  # noqa: BLE001
            return {"error": fail_text(exc)}
        what = out.pending("hay_que_calcularlo")
        if what and "consultar_sql" in by_name and not state["recalculated"] and state["round"] < max_rounds:
            return {"calculate": True, "recalculated": True, "feedback": CALC_FEEDBACK.format(what=what)}
        unverified = unsupported_numbers(out.answer, known)
        retry_error = None
        if unverified:  # una sola oportunidad de corregirse
            feedback = NUMBERS_FEEDBACK.format(answer=out.answer, numbers=", ".join(unverified))
            try:
                out = llm.structured(TOOL_SYNTH_SYSTEM, user + feedback, ToolSynthesis)
                unverified = unsupported_numbers(out.answer, known)
            except Exception as exc:  # noqa: BLE001  queda la primera respuesta, con el aviso
                retry_error = fail_text(exc)
        answered = out.answered != "nada"
        used = [items[i - 1] for i in dict.fromkeys(out.used_evidence) if 1 <= i <= len(items)] if answered else []
        auto = answered and not used
        if auto:
            used = items  # el modelo se olvido de citar: se cita todo lo que tuvo a la vista y se avisa
        answer = out.answer + (UNVERIFIED[language].format(what=", ".join(unverified)) if unverified else "")
        return {"answer": answer, "grounded": answered and not unverified, "used": used, "auto_cited": auto,
                "missing": out.pending("hay_que_calcularlo", "no_esta"), "unverified": unverified, "retry_error": retry_error,
                "history": with_history(state, answer, ";\n".join(q["consulta"] for q in sql_results(used, state["tool_calls"])))}

    def fail(state: ToolState) -> dict:
        detail, language = state.get("error") or "", state.get("language", "es")
        if detail.startswith("QUOTA:"):
            answer = message("quota_day" if quota_scope(detail) == "day" else "quota", language)
        else:
            answer = message("error", language, detail=detail)
        return {"answer": answer, "grounded": False, "used": [], "history": with_history(state, answer)}

    g = StateGraph(ToolState)
    for name, fn in [("choose", choose), ("reply_direct", reply_direct), ("execute", execute),
                     ("synthesize", synthesize), ("fail", fail)]:
        g.add_node(name, fn)
    g.add_edge(START, "choose")
    g.add_conditional_edges("choose", after_choose, ["fail", "reply_direct", "execute", "synthesize", "choose"])
    g.add_edge("reply_direct", END)
    g.add_conditional_edges("execute", after_execute, ["fail", "choose", "synthesize", END])
    g.add_conditional_edges("synthesize", lambda s: "fail" if s.get("error") else "choose" if s.get("calculate") else END,
                            ["fail", "choose", END])
    g.add_edge("fail", END)
    return g.compile(checkpointer=checkpointer or MemorySaver())


class ToolAgent:
    """Misma interfaz que Agent (graph.py): preguntar y recibir un AgentResponse."""

    def __init__(self, llm: LLM, tools: Sequence[Tool], **kwargs: Any) -> None:
        self.tools = list(tools)
        self.graph = build_tool_graph(llm, self.tools, **kwargs)

    def ask(self, question: str, thread_id: str = "default", metadata: dict[str, Any] | None = None,
            tags: list[str] | None = None) -> AgentResponse:
        if len(question) > MAX_QUESTION_CHARS:  # no se gasta una llamada
            return AgentResponse(answer=TOO_LONG["es"].format(limit=MAX_QUESTION_CHARS), route="none", grounded=False)
        state = self.graph.invoke({"question": question, **_RESET}, config={
            "configurable": {"thread_id": thread_id},
            "run_name": "agente-herramientas",
            "tags": ["telemetria", "modo-herramientas", *(tags or [])],
            "metadata": metadata or {},
        })
        return to_response(state)

    def is_new(self, thread_id: str) -> bool:
        """True si en esa conversacion todavia no se pregunto nada."""
        return not self.graph.get_state({"configurable": {"thread_id": thread_id}}).values.get("history")

    def remember(self, thread_id: str, question: str, res: AgentResponse) -> None:
        """Suma a la conversacion una respuesta que no salio del grafo, para que se pueda repreguntar."""
        config = {"configurable": {"thread_id": thread_id}}
        history = with_history({"question": question, "history": self.graph.get_state(config).values.get("history")}, res.answer, res.sql)
        self.graph.update_state(config, {"history": history}, as_node="synthesize")


def to_response(state: dict[str, Any]) -> AgentResponse:
    calls = state["tool_calls"]
    asked = {c["tool"] for c in calls}
    uses_docs, uses_db = "buscar_manuales" in asked, bool(asked - {"buscar_manuales"})
    route = ("refuse" if state["refused"] else "both" if uses_docs and uses_db
             else "docs" if uses_docs else "sql" if uses_db else "none")
    used = state["used"]
    # Las consultas SQL citadas, con sus filas juntas. Si no se cito ninguna, las que se ejecutaron.
    queries = sql_results(used, calls)
    totals = [q.get("filas_en_total", len(q["filas"])) for q in queries]
    reasons = [d["reason"] for d in state["decisions"] if d["action"] == "consultar"] or \
        [d["reason"] for d in state["decisions"]]
    return AgentResponse(
        answer=state["answer"],
        route=route,
        route_reason=reasons[-1] if reasons else "",
        sql=";\n".join(q["consulta"] for q in queries) or None,
        rows=[row for q in queries for row in q["filas"]] if queries else None,
        rows_truncated=any(q["recortado"] for q in queries),
        rows_total=sum(totals) if queries and None not in totals else None,
        periods=list(dict.fromkeys(p for q in queries for p in q.get("periodo_consultado", []))),
        missing=state["missing"] or None,
        unverified=state["unverified"],
        retry_error=state["retry_error"],
        sources=[Source(**i["data"]) for i in used if i["kind"] == "doc"],
        refused=state["refused"],
        grounded=state["grounded"],
        auto_cited=state["auto_cited"],
        error=(state["error"].removeprefix("QUOTA:") or None) if state.get("error") else None,
        decisions=[ToolDecision(**d) for d in state["decisions"]],
        tool_calls=[ToolCall(**c) for c in calls],
        data_sources=[DataSource(tool=i["data"]["tool"], args=i["data"]["args"], detail=_describe(i["data"]),
                                 called_at=i["data"]["called_at"]) for i in used if i["kind"] == "data"],
    )
