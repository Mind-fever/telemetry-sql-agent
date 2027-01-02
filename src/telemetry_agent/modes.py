"""Arma el agente en el modo pedido. Lo usan la terminal, la interfaz y la evaluacion."""

from __future__ import annotations

from . import graph
from .config import get_settings
from .embeddings import Embedder, get_embedder
from .llm import LLM, get_llm

MODES = ("actual", "herramientas")


def create_agent(mode: str | None = None, llm: LLM | None = None, embedder: Embedder | None = None):
    """mode: si falta, el de MODO_AGENTE, y si tampoco esta, el actual."""
    mode = mode or get_settings().agent_mode
    if mode not in MODES:
        raise ValueError(f"MODO_AGENTE tiene que ser uno de: {', '.join(MODES)}. Se recibio: {mode}")
    if mode == "actual":
        given = {"llm": llm, "embedder": embedder}
        return graph.Agent(**{k: v for k, v in given.items() if v is not None})
    from .tool_graph import ToolAgent
    from .tools import build_tools

    return ToolAgent(llm or get_llm(), build_tools(embedder or get_embedder()))
