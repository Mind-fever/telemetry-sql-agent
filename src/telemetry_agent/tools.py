"""Herramientas del agente. Es el unico lugar donde se definen.

El grafo (tool_graph.py) y el servidor MCP (mcp_server.py) usan esta misma lista: por eso una
herramienta da el mismo resultado desde los dos. Cada una tiene un nombre, una descripcion, sus
parametros como modelo de pydantic y una funcion que devuelve un diccionario que se puede pasar a JSON.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

import psycopg
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .config import TIMEZONE, get_settings
from .db import run_readonly
from .embeddings import Embedder
from .retriever import retrieve

MAX_PERIOD = timedelta(days=31)


class ToolError(Exception):
    """La herramienta no pudo responder. El mensaje se le muestra al modelo para que corrija."""

    def __init__(self, message: str, *, write_attempt: bool = False) -> None:
        super().__init__(message)
        self.write_attempt = write_attempt


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    args: type[BaseModel]
    run: Callable[[Any], dict[str, Any]]


def call_tool(tool: Tool, raw_args: dict[str, Any]) -> dict[str, Any]:
    """Valida los parametros y ejecuta. Cualquier problema previsible sale como ToolError."""
    try:
        args = tool.args(**raw_args)
    except ValidationError as exc:
        detail = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
        raise ToolError(f"Parametros invalidos: {detail}") from exc
    try:
        return tool.run(args)
    except psycopg.Error as exc:
        raise ToolError(f"Error de la base de datos: {str(exc).splitlines()[0][:300]}") from exc


# ----------------------------------------------------------------- telemetria
class TelemetryArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    activo: str = Field(pattern=r"^[a-z0-9_-]+$", description="Equipo, por ejemplo equipo-1")
    variable: str = Field(pattern=r"^[a-z0-9_-]+$", description="Variable medida, por ejemplo temperatura")
    desde: datetime | None = Field(
        default=None, description="Inicio del periodo, incluido (ISO 8601 con zona). Si falta: una hora antes de hasta")
    hasta: datetime | None = Field(
        default=None, description="Fin del periodo, excluido (ISO 8601 con zona). Si falta: ahora")
    muestras: int = Field(default=5, ge=1, le=100, description="Cuantas de las ultimas mediciones devolver")


_WHERE = "activo = %s and variable = %s and hora >= %s and hora < %s and ts_ns >= %s and ts_ns < %s"

_SUMMARY_SQL = f"""
select count(*) as cantidad, min(valor) as minimo, max(valor) as maximo,
       round(avg(valor)::numeric, 6) as promedio,
       min(unidad) as unidad, max(unidad) as otra_unidad, array_agg(distinct fuente) as fuentes
from telemetria.mediciones where {_WHERE}"""

_LAST_SQL = f"""
select valor, unidad, hora, ts_ns::text as hora_ns, fuente
from telemetria.mediciones where {_WHERE}
order by ts_ns desc, fuente limit %s"""

_KNOWN_SQL = "select exists (select 1 from telemetria.mediciones where activo = %s and variable = %s) as conocida"

# Todos los pares equipo y variable. Un "select distinct" leeria la tabla entera; esto salta por el
# indice de un par al siguiente, asi que cuesta segun cuantos pares hay y no cuantas mediciones.
_CATALOG_SQL = """
with recursive pares as (
    (select activo, variable from telemetria.mediciones order by activo, variable limit 1)
    union all
    select s.activo, s.variable from pares p cross join lateral (
        select activo, variable from telemetria.mediciones m
        where (m.activo, m.variable) > (p.activo, p.variable)
        order by activo, variable limit 1) s
)
select activo, string_agg(variable, ', ' order by variable) as variables
from pares group by activo order by activo"""

_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def _to_ns(moment: datetime) -> int:
    """Nanosegundos exactos: con enteros, porque un float no alcanza para 19 cifras."""
    return ((moment - _EPOCH) // timedelta(microseconds=1)) * 1000


def telemetry_catalog() -> list[dict[str, Any]]:
    """Equipos y variables que alguna vez tuvieron una medicion."""
    return run_readonly(_CATALOG_SQL, max_rows=500).rows


def query_telemetry(args: TelemetryArgs) -> dict[str, Any]:
    zone = ZoneInfo(TIMEZONE)
    end = args.hasta or datetime.now(timezone.utc)
    end = end if end.tzinfo else end.replace(tzinfo=zone)  # sin zona: la de la planta
    start = args.desde or end - timedelta(hours=1)
    start = start if start.tzinfo else start.replace(tzinfo=zone)
    if start >= end:
        raise ToolError("El periodo esta vacio: desde tiene que ser anterior a hasta.")
    if end - start > MAX_PERIOD:
        raise ToolError(f"El periodo supera el maximo de {MAX_PERIOD.days} dias.")

    # hora elige las particiones a leer; ts_ns es el indice dentro de cada una.
    where = (args.activo, args.variable, start, end, _to_ns(start), _to_ns(end))
    out: dict[str, Any] = {
        "tabla": "telemetria.mediciones",
        "activo": args.activo,
        "variable": args.variable,
        "periodo": {"desde": start.astimezone(zone).isoformat(), "hasta": end.astimezone(zone).isoformat()},
    }
    summary = run_readonly(_SUMMARY_SQL, where).rows[0]
    if summary["cantidad"] == 0:
        known = run_readonly(_KNOWN_SQL, (args.activo, args.variable)).rows[0]["conocida"]
        out |= {"sin_datos": True, "cantidad": 0,
                "motivo": "sin_mediciones_en_el_periodo" if known else "equipo_o_variable_sin_ninguna_medicion"}
        if not known:
            out["disponibles"] = telemetry_catalog()
        return out
    if summary["unidad"] != summary["otra_unidad"]:
        raise ToolError("Hay mas de una unidad en el periodo: el resumen no seria valido.")
    last = run_readonly(_LAST_SQL, (*where, args.muestras), max_rows=args.muestras).rows
    return out | {
        "sin_datos": False,
        "cantidad": summary["cantidad"],
        "unidad": summary["unidad"],
        "fuentes": summary["fuentes"],
        "minimo": summary["minimo"],
        "maximo": summary["maximo"],
        "promedio": summary["promedio"],
        # hora_ns va como texto: un cliente de JavaScript redondea los enteros de 19 cifras.
        "ultimas": last,
    }


# ------------------------------------------------------------------- manuales
class ManualsArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    consulta: str = Field(min_length=3, max_length=500, description="Que buscar, en castellano y con palabras completas")


def build_tools(
    embedder: Embedder,
    *,
    retrieve_fn: Callable[..., list[dict]] = retrieve,
    telemetry: bool | None = None,
) -> list[Tool]:
    """Las herramientas disponibles segun la configuracion."""
    settings = get_settings()
    telemetry = settings.telemetry_connected if telemetry is None else telemetry

    def search_manuals(args: ManualsArgs) -> dict[str, Any]:
        found = retrieve_fn(args.consulta, embedder, settings.retrieval_top_k)
        return {"fragmentos": [{k: c[k] for k in ("archivo", "pagina", "texto")} for c in found]}

    tools = [Tool(
        "buscar_manuales",
        "Busca en los PDF de la planta: manual de mantenimiento preventivo (tareas y frecuencias), procedimiento de "
        "respuesta a alarmas (umbrales, que hacer y en cuanto tiempo) y politica de ordenes (prioridades, plazos, "
        "bloqueo y etiquetado, cierre). Devuelve fragmentos con archivo y pagina.",
        ManualsArgs, search_manuals,
    )]
    if telemetry:
        tools.append(Tool(
            "consultar_telemetria",
            "Mediciones de un equipo guardadas por el middleware: cantidad, minimo, maximo, promedio y las ultimas "
            "mediciones de una variable en un periodo, con su unidad y su hora original. Si no hay datos lo informa.",
            TelemetryArgs, query_telemetry,
        ))
    return tools
