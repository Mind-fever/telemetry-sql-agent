"""Lo que se dice sin el modelo y lo que se recuerda de la conversacion."""

from __future__ import annotations

from typing import Any

from .errors import report

HISTORY_TURNS = 4

MESSAGES = {
    "refused": {
        "es": "Solo puedo consultar informacion de la planta. No puedo crear, modificar ni borrar datos.",
        "en": "I can only look up plant information. I can't create, modify or delete data.",
    },
    "sql_failed": {
        "es": "No pude obtener ese dato de la base de datos. Probá reformular la pregunta.",
        "en": "I couldn't get that data from the database. Try rephrasing the question.",
    },
    "no_connection": {
        "es": "La base de datos no responde, así que no pude consultar ese dato. Probá de nuevo en unos minutos.",
        "en": "The database is not responding, so I couldn't look that up. Please try again in a few minutes.",
    },
    "none": {
        "es": "Hola, soy el asistente de la planta. Puedo responder sobre equipos, alarmas y órdenes de mantenimiento, y sobre los manuales y procedimientos.",
        "en": "Hi, I'm the plant assistant. I can answer about equipment, alarms and maintenance orders, and about the manuals and procedures.",
    },
    "no_docs": {
        "es": "No encontré esa información en los documentos disponibles.",
        "en": "I couldn't find that information in the available documents.",
    },
    "error": {
        "es": "No pude completar la consulta por un problema técnico: {detail}",
        "en": "I couldn't complete the request because of a technical problem: {detail}",
    },
    "quota": {
        "es": "Se alcanzó el límite de uso del modelo de lenguaje (capa gratuita). Probá de nuevo en un minuto.",
        "en": "The language model usage limit was reached (free tier). Please try again in a minute.",
    },
    "quota_day": {
        "es": "Se alcanzó el límite diario de uso del modelo de lenguaje (capa gratuita). Se renueva al día siguiente.",
        "en": "The daily usage limit of the language model was reached (free tier). It resets the next day.",
    },
}


def message(key: str, language: str, **kw: str) -> str:
    return MESSAGES[key].get(language, MESSAGES[key]["es"]).format(**kw)


def format_history(history: list[dict[str, Any]] | None, *, with_sql: bool = False) -> str:
    """El ultimo intercambio va casi entero: es al que suele referirse una pregunta de seguimiento."""
    if not history:
        return "(sin historial)"
    lines = []
    recent = history[-HISTORY_TURNS:]
    for i, turn in enumerate(recent, start=1):
        last = i == len(recent)
        lines.append(f"Usuario: {turn['q']}")
        lines.append(f"Asistente: {turn['a'][:1500 if last else 400]}")
        if with_sql and last and turn.get("sql"):
            lines.append(f"Consulta que se uso para responder: {turn['sql'][:2000]}")
    return "\n".join(lines)


def with_history(state: dict[str, Any], answer: str, sql: str | None = None) -> list[dict[str, Any]]:
    turn = {"q": state["question"], "a": answer} | ({"sql": sql} if sql else {})
    return [*(state.get("history") or []), turn][-HISTORY_TURNS:]


def fail_text(exc: Exception) -> str:
    """Anota el error y devuelve lo que se puede mostrar. "QUOTA:" adelante si se agoto el cupo."""
    text, quota = report(exc)
    return ("QUOTA:" if quota else "") + text
