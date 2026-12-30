"""Tipos compartidos: la salida estructurada del modelo y la respuesta del agente.

AgentResponse es el contrato descrito en specs/001-agente-sql-telemetria/contracts/agent-response.md.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

Route = Literal["sql", "docs", "both", "none", "refuse"]


class RouteDecision(BaseModel):
    """Decision del nodo router: que fuente usar para esta pregunta."""

    route: Route = Field(description="sql, docs, both, none o refuse")
    reason: str = Field(description="Justificacion de una frase de por que se eligio esa ruta")
    language: Literal["es", "en"] = Field(description="Idioma de la pregunta del usuario")
    direct_reply: str | None = Field(
        default=None,
        description="Solo para none o refuse: la respuesta final al usuario, en su idioma. Vacio en las demas rutas.",
    )


class SynthesisOutput(BaseModel):
    """Salida del nodo synthesize."""

    answer: str = Field(description="Respuesta final, en el idioma de la pregunta, basada solo en la evidencia")
    grounded: bool = Field(description="False si la evidencia no alcanza para responder")
    used_fragments: list[int] = Field(
        default_factory=list,
        description="Numeros de los fragmentos de documentos que se usaron para responder (los de la lista)",
    )


class Source(BaseModel):
    archivo: str
    pagina: int
    texto: str


class ToolSynthesis(BaseModel):
    """Salida de la sintesis en el modo con herramientas."""

    answer: str = Field(description="Respuesta final, en el idioma de la pregunta, basada solo en la evidencia")
    grounded: bool = Field(description="False si la evidencia no alcanza para responder")
    used_evidence: list[int] = Field(
        default_factory=list, description="Numeros de TODAS las evidencias que respaldan la respuesta"
    )


class ToolCall(BaseModel):
    """Registro de una llamada a una herramienta: que se eligio, con que parametros y que devolvio."""

    round: int
    tool: str
    args: dict[str, Any]
    ok: bool
    error: str | None = None
    result: dict[str, Any] | None = None
    called_at: str


class ToolDecision(BaseModel):
    """Registro de una decision, tambien cuando no se eligio ninguna fuente (principio III)."""

    round: int
    action: str
    reason: str
    needed: list[str] = Field(default_factory=list)  # las que el modelo dijo que hacen falta
    direct_reason: str | None = None  # por que se podia responder sin consultar
    tools: list[str] = Field(default_factory=list)  # las que se van a ejecutar
    calls: list[dict[str, Any]] = Field(default_factory=list)  # todo lo que indico el modelo, con sus parametros


class DataSource(BaseModel):
    """Cita de una consulta a la base usada en la respuesta (modo con herramientas)."""

    tool: str
    args: dict[str, Any]
    detail: str
    called_at: str


class AgentResponse(BaseModel):
    answer: str
    route: Route
    route_reason: str = ""
    sql: str | None = None
    rows: list[dict[str, Any]] | None = None
    rows_truncated: bool = False
    sources: list[Source] = Field(default_factory=list)
    refused: bool = False
    grounded: bool = True
    error: str | None = None
    # Solo en el modo con herramientas; en el modo actual quedan vacios.
    decisions: list[ToolDecision] = Field(default_factory=list)
    tool_calls: list[ToolCall] = Field(default_factory=list)
    data_sources: list[DataSource] = Field(default_factory=list)
    auto_cited: bool = False  # el modelo no dijo que evidencia uso y se cito toda la que tuvo a la vista
