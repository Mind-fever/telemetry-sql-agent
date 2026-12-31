"""Interfaz de chat del agente (Streamlit).

Ejecutar con: streamlit run app/streamlit_app.py
"""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

import streamlit as st

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "src"), str(Path(__file__).resolve().parent)]

from ejemplos import EXAMPLES, SAVED  # noqa: E402

from telemetry_agent.config import get_settings, tracing_enabled  # noqa: E402
from telemetry_agent.errors import ConfigError, quota_scope, report  # noqa: E402
from telemetry_agent.models import AgentResponse  # noqa: E402

ROUTE_LABEL = {
    "sql": "Base de datos",
    "docs": "Documentos",
    "both": "Base de datos y documentos",
    "none": "Ninguna fuente",
    "refuse": "Pedido rechazado (solo lectura)",
}

st.set_page_config(page_title="Telemetría y mantenimiento", page_icon="🛠️", layout="wide")


@st.cache_resource(show_spinner="Iniciando el agente...")
def load_agent():
    from telemetry_agent.answers import CachedAgent
    from telemetry_agent.modes import create_agent

    agent = create_agent()
    # Con telemetria en vivo, la misma pregunta cambia de respuesta: no se guarda ninguna.
    live = get_settings().telemetry_connected
    return CachedAgent(agent, SAVED) if hasattr(agent, "remember") and not live else agent


def render_details(res: AgentResponse) -> None:
    label = ROUTE_LABEL.get(res.route, res.route)
    summary = [f"**Fuente:** {label}"]
    if res.periods:
        summary.append(f"**Período consultado:** {' · '.join(res.periods)}")
    if res.missing:
        summary.append(f"**Falta:** {res.missing}")
    if res.cached:
        summary.append("Respuesta guardada: es la misma pregunta y los datos no cambiaron.")
    st.caption("  \n".join(summary))
    if res.sql:
        with st.expander("Consulta SQL ejecutada"):
            st.code(res.sql, language="sql")
    if res.rows is not None:
        total = f" de {res.rows_total}" if res.rows_total and res.rows_truncated else "+" if res.rows_truncated else ""
        with st.expander(f"Filas devueltas ({len(res.rows)}{total})"):
            st.dataframe(res.rows, use_container_width=True)
            if res.rows_truncated:
                st.caption("El resultado se recortó al máximo permitido.")
    if res.sources:
        with st.expander(f"Documentos citados ({len(res.sources)})"):
            for s in res.sources:
                st.markdown(f"**{s.archivo}**, página {s.pagina}")
                st.text(s.texto)
    if res.decisions:
        with st.expander(f"Qué decidió consultar ({len(res.tool_calls)})"):
            for d in res.decisions:
                st.markdown(f"**{d.action}**: {d.reason}")
            for c in res.tool_calls:
                st.markdown(f"`{c.tool}`" + ("" if c.ok else f" falló: {c.error}"))
                st.json(c.args, expanded=False)
    if res.data_sources:
        with st.expander(f"Datos citados ({len(res.data_sources)})"):
            for d in res.data_sources:
                st.text(f"{d.detail}\nConsultado: {d.called_at}")


def offer_examples(agent) -> None:
    if hasattr(agent, "has_examples") and agent.has_examples():
        st.info("Mientras tanto, los ejemplos de la izquierda responden igual en una conversación nueva.")


def ask(agent, question: str) -> None:
    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)
    limit = get_settings().session_max_questions
    with st.chat_message("assistant"):
        with st.spinner("Pensando..."):
            try:
                res = agent.saved(question, st.session_state.thread_id) if hasattr(agent, "saved") else None
                if res is None and st.session_state.asked >= limit:
                    st.warning(f"Llegaste a las {limit} preguntas de esta visita. Es una demostración con un cupo diario "
                               "compartido.")
                    offer_examples(agent)
                    return
                if res is None:
                    st.session_state.asked += 1
                    res = agent.ask(question, st.session_state.thread_id)
            except Exception as exc:  # noqa: BLE001
                st.error(f"No se pudo procesar la pregunta: {report(exc)[0]}")
                return
        st.markdown(res.answer)
        render_details(res)
        if quota_scope(res.error):
            offer_examples(agent)
    st.session_state.messages.append({"role": "assistant", "content": res.answer, "response": res})


def main() -> None:
    if "messages" not in st.session_state:
        st.session_state.messages = []
        st.session_state.thread_id = uuid.uuid4().hex
        st.session_state.asked = 0  # no vuelve a cero con "Nueva conversación"

    st.title("Asistente de telemetría y mantenimiento industrial")
    st.caption("Planta ficticia. Responde con datos de la base y con los manuales en PDF. Solo consulta, no modifica nada.")

    with st.sidebar:
        st.subheader("Probá con")
        for i, example in enumerate(EXAMPLES):
            if st.button(example, key=f"ex{i}", use_container_width=True):
                st.session_state.pending = example
        if st.button("Nueva conversación", use_container_width=True):
            st.session_state.messages = []
            st.session_state.thread_id = uuid.uuid4().hex
            st.rerun()
        st.divider()
        s = get_settings()
        st.caption(f"Modelo: `{s.gemini_model}`")
        st.caption(f"Modo: {s.agent_mode}")
        st.caption("Trazas en LangSmith: " + ("activadas" if tracing_enabled() else "desactivadas"))

    agent = st.session_state.get("_agent_override")
    if agent is None:
        try:
            agent = load_agent()
        except Exception as exc:  # noqa: BLE001
            hint = " Revisá el archivo .env (ver .env.example)." if isinstance(exc, ConfigError) else ""
            st.error(f"No se pudo iniciar el agente.{hint}\n\nDetalle: {report(exc)[0]}")
            st.stop()

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg["role"] == "assistant" and "response" in msg:
                render_details(msg["response"])

    question = st.chat_input("Escribí tu pregunta en castellano o en inglés", max_chars=1000)
    question = question or st.session_state.pop("pending", None)
    if question:
        ask(agent, question)


main()
