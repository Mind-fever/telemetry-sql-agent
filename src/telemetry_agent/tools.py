"""Herramientas del agente. Es el unico lugar donde se definen.

El grafo (tool_graph.py) y el servidor MCP (mcp_server.py) usan esta misma lista: por eso una
herramienta da el mismo resultado desde los dos. Cada una tiene un nombre, una descripcion, sus
parametros como modelo de pydantic y una funcion que devuelve un diccionario que se puede pasar a JSON.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

import psycopg
import sqlglot
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlglot import exp

from .config import ALLOWED_TABLES, TIMEZONE, get_settings
from .db import QueryResult, cut_to_size, run_readonly
from .embeddings import Embedder
from .equipment import card, compare, find_asset, plant_code, registry
from .errors import logger
from .prompts import SQL_RULES
from .retriever import retrieve
from .schema_context import build_schema_context, column_comments, data_period, plant_names, reference_date
from .sql_guard import validate_sql
from .sql_meaning import column_meanings
from .sql_period import queried_periods

MAX_PERIOD = timedelta(days=31)
NO_CONNECTION = "No se pudo conectar con la base de datos."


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
    # Lo que hay que saber para completar los parametros y se lee de la base: tablas, equipos.
    guide: Callable[[], str] = lambda: ""
    # Que dia es "hoy" para estos datos: plant_today, o la fecha de referencia si no se actualizan.
    today: Callable[[], date] | None = None
    # Nombres propios de estos datos: codigos de equipos, areas.
    names: Callable[[], list[str]] = lambda: []


def mentions_data(question: str, tools: Sequence[Tool]) -> bool:
    """True si la pregunta nombra algo que existe en los datos de alguna herramienta. "p104" vale por "P-104"."""
    def fold(text: str) -> str:
        return "".join(c for c in unicodedata.normalize("NFD", text.lower()) if unicodedata.category(c) != "Mn")

    names: list[str] = []
    for tool in tools:
        try:
            names += tool.names()
        except Exception:  # noqa: BLE001  sin base no se puede comprobar: vale lo que dijo el modelo
            continue
    text = fold(question)
    return any(re.search(rf"(?<!\w){'[- ]?'.join(map(re.escape, re.split('[- ]', fold(n))))}(?!\w)", text) for n in names if n)


def calendar(today: date) -> str:
    """Las fechas relativas ya resueltas, para que el modelo no tenga que calcularlas."""
    month = today.replace(day=1)
    before = (month - timedelta(days=1)).replace(day=1)
    after = (month + timedelta(days=31)).replace(day=1)
    monday = today - timedelta(days=today.weekday())
    return (f"- hoy: {today}\n- ayer: {today - timedelta(days=1)}\n"
            f"- esta semana: desde {monday} incluido hasta {monday + timedelta(days=7)} excluido\n"
            f"- la semana pasada: desde {monday - timedelta(days=7)} incluido hasta {monday} excluido\n"
            f"- este mes: desde {month} incluido hasta {after} excluido\n"
            f"- el mes pasado: desde {before} incluido hasta {month} excluido")


def reference_dates() -> str:
    """Las fechas relativas de los datos de ejemplo, que no se actualizan. Las usa el modo actual."""
    return f"Fechas, ya calculadas. Son las de los datos, no las del reloj:\n{calendar(date.fromisoformat(reference_date()))}"


def plant_today() -> date:
    return datetime.now(ZoneInfo(TIMEZONE)).date()


def describe_guide(tool: Tool) -> str:
    """La guia de la herramienta. Si no se puede leer la base, sigue sin ella: el error aparece al consultar."""
    try:
        return tool.guide()
    except Exception:  # noqa: BLE001
        return f"(No se pudo leer la descripcion de los datos de {tool.name}.)"


def describe_dates(tool: Tool) -> str:
    """Las fechas de los datos de la herramienta. Aparte de la guia: si una falla, la otra sirve igual."""
    try:
        return calendar(tool.today()) if tool.today else ""
    except Exception:  # noqa: BLE001
        return f"(No se pudo leer la fecha de los datos de {tool.name}.)"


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
        if exc.sqlstate is None:  # no se pudo conectar: el detalle trae el servidor y el usuario
            raise ToolError(NO_CONNECTION) from exc
        raise ToolError(f"Error de la base de datos: {str(exc).splitlines()[0][:300]}") from exc


# ----------------------------------------------------------------- telemetria
class TelemetryArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    activo: str = Field(pattern=r"^[A-Za-z0-9_-]+$", description="Equipo, por ejemplo equipo-1, o su codigo en la planta si lo tiene")
    variable: str = Field(pattern=r"^[a-z0-9_-]+$", description="Variable medida, por ejemplo temperatura")
    desde: datetime | None = Field(
        default=None, description="Inicio del periodo, incluido (ISO 8601 con zona). Si falta: una hora antes de hasta")
    hasta: datetime | None = Field(
        default=None, description="Fin del periodo, excluido (ISO 8601 con zona). Para un dia entero va la hora 00:00 "
        "del dia siguiente, no 23:59:59. Si falta: ahora")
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


def telemetry_catalog(known: dict[str, dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Equipos y variables que alguna vez tuvieron una medicion, con su codigo de la planta si esta registrado."""
    rows = run_readonly(_CATALOG_SQL, max_rows=500).rows
    return [r | ({"codigo": known[r["activo"]]["codigo"]} if r["activo"] in (known or {}) else {}) for r in rows]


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

    known = registry()
    asset = find_asset(args.activo, known) or args.activo
    period = {"desde": start.astimezone(zone).isoformat(), "hasta": end.astimezone(zone).isoformat()}
    if asset == args.activo and asset not in (known or {}):
        if known is not None and (code := plant_code(asset)):
            return {"tabla": "telemetria.mediciones", "activo": code, "variable": args.variable, "periodo": period,
                    "sin_datos": True, "cantidad": 0, "motivo": "equipo_de_la_planta_sin_telemetria"}
        if asset != asset.lower():  # la telemetria solo usa minusculas: es un codigo que no se sabe a cual corresponde
            names = ", ".join(r["activo"] for r in telemetry_catalog())
            raise ToolError(f"No se sabe que equipo con telemetria es {asset}. Los que hay: {names}.")

    # hora elige las particiones a leer; ts_ns es el indice dentro de cada una.
    where = (asset, args.variable, start, end, _to_ns(start), _to_ns(end))
    out: dict[str, Any] = {
        "tabla": "telemetria.mediciones",
        "activo": asset,
        "variable": args.variable,
        "periodo": period,
        **card(asset, known),
    }
    summary = run_readonly(_SUMMARY_SQL, where).rows[0]
    if summary["cantidad"] == 0:
        measured = run_readonly(_KNOWN_SQL, (asset, args.variable)).rows[0]["conocida"]
        out |= {"sin_datos": True, "cantidad": 0,
                "motivo": "sin_mediciones_en_el_periodo" if measured else "equipo_o_variable_sin_ninguna_medicion"}
        if not measured:
            out["disponibles"] = telemetry_catalog(known)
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
        **(compare(out["ficha"]["codigo"], args.variable, summary["unidad"], last[0]["valor"], summary["maximo"]) if out.get("ficha") else {}),
        # hora_ns va como texto: un cliente de JavaScript redondea los enteros de 19 cifras.
        "ultimas": last,
    }


def telemetry_guide() -> str:
    known = registry()
    lines = []
    for r in telemetry_catalog(known):
        row = (known or {}).get(r["activo"])
        name = "" if known is None else f" = {row['codigo']} ({row['tipo']})" if row and row["tipo"] else " (sin ficha)"
        lines.append(f"  - {r['activo']}{name}: {r['variables']}")
    return "Equipos con telemetria y sus variables:\n" + ("\n".join(lines) or "  (todavia no hay mediciones)")


# ------------------------------------------------------------------------ sql
_CLOCK = tuple(getattr(exp, n) for n in ("CurrentDate", "CurrentTime", "CurrentTimestamp", "Localtime", "Localtimestamp")
               if hasattr(exp, n))
_CLOCK_TEXT = re.compile(r"^\s*(now|today|yesterday|tomorrow)\b", re.IGNORECASE)  # PostgreSQL los convierte en fecha
_CLOCK_NAMES = {"now", "clock_timestamp", "statement_timestamp", "transaction_timestamp", "timeofday"}


def uses_server_clock(query: str) -> bool:
    tree = sqlglot.parse_one(query, read="postgres")
    return any(
        isinstance(n, _CLOCK) or (isinstance(n, exp.Anonymous) and n.name.lower() in _CLOCK_NAMES)
        or (isinstance(n, exp.Literal) and n.is_string and _CLOCK_TEXT.match(n.this) and len(n.this) < 30 and "(" not in n.this)
        for n in tree.walk())


def _evaluate_dates(expressions: list[str]) -> list[datetime]:
    """Resuelve las cuentas de fechas de una consulta ya validada, en la hora de la planta."""
    columns = ", ".join(f"({e})::timestamptz at time zone '{TIMEZONE}' as f{i}" for i, e in enumerate(expressions))
    return [datetime.fromisoformat(v) for v in run_readonly(f"select {columns}").rows[0].values()]


def periods_of(query: str) -> list[str]:
    """El periodo consultado. Es informacion de mas: si no se puede leer, la respuesta sale igual."""
    try:
        return queried_periods(query, _evaluate_dates)
    except Exception:  # noqa: BLE001
        logger.warning("No se pudo leer el periodo de la consulta.", exc_info=True)
        return []


def meanings_of(query: str, columns: list[str]) -> dict[str, str]:
    """Que es cada columna del resultado. Si no se puede saber, la respuesta sigue sirviendo sin esto."""
    try:
        return column_meanings(query, columns, column_comments())
    except Exception:  # noqa: BLE001
        logger.warning("No se pudo leer que significan las columnas.", exc_info=True)
        return {}


def count_rows(query: str) -> int | None:
    """Cuantas filas tiene el resultado entero. Solo se pide si se recorto."""
    try:
        return run_readonly(f"select count(*) as n from (\n{query}\n) as resultado").rows[0]["n"]
    except psycopg.Error:  # por ejemplo, tarda demasiado
        return None


class SqlArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    consulta: str = Field(min_length=1, max_length=4000, description="Una sola sentencia SELECT de PostgreSQL")


def sql_tool(telemetry: bool) -> Tool:
    """SQL escrito por el modelo, con el mismo validador que el modo actual."""
    # Conectado al middleware, las mediciones salen solo de la telemetria: lecturas es una tabla de ejemplo.
    allowed = tuple(t for t in ALLOWED_TABLES if not (telemetry and t == "lecturas"))

    def query(args: SqlArgs) -> dict[str, Any]:
        checked = validate_sql(args.consulta, allowed)
        if not checked.ok:
            raise ToolError(checked.reason, write_attempt=checked.kind == "not_read_only")
        if not telemetry and uses_server_clock(checked.sql):
            raise ToolError(f"No uses la fecha del servidor: para estos datos hoy es {reference_date()}. Escribi la fecha.")
        full: QueryResult = run_readonly(checked.sql)
        found, shortened = cut_to_size(full)
        out = {"consulta": checked.sql, "columnas": found.columns}
        if meanings := meanings_of(checked.sql, found.columns):
            out["significado_de_columnas"] = meanings  # justo antes de las filas: lejos, el modelo no lo relaciona
        out |= {"filas": found.rows, "recortado": found.truncated}
        if periods := periods_of(checked.sql):
            out["periodo_consultado"] = periods
        if found.truncated:
            out["filas_en_total"] = count_rows(checked.sql) if full.truncated else len(full.rows)
        if shortened:
            out["textos_acortados"] = True
        return out if telemetry else {"periodo_con_datos": data_period(), **out}

    def guide() -> str:
        note = ("Las mediciones no estan en estas tablas: usa consultar_telemetria." if telemetry else
                "Para estas tablas, hoy es la fecha de referencia, no la del reloj: los datos no se actualizan.")
        # El ultimo ejemplo de las reglas usa lecturas.
        rules = SQL_RULES.split("Pregunta: como evoluciono")[0].rstrip() if telemetry else SQL_RULES
        return f"Tablas para consultar_sql:\n{build_schema_context(allowed)}\n{note}\n\nReglas para consultar_sql:\n{rules}"

    return Tool(
        "consultar_sql",
        "Consulta de solo lectura sobre los datos registrados de la planta: areas, tecnicos, equipos, sensores, "
        + ("" if telemetry else "lecturas, ") + "alarmas y ordenes de mantenimiento. Sirve para contar, listar, sumar o comparar.",
        SqlArgs, query, guide,
        today=plant_today if telemetry else lambda: date.fromisoformat(reference_date()),
        names=lambda: plant_names(),
    )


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
    ), sql_tool(telemetry)]
    if telemetry:
        tools.append(Tool(
            "consultar_telemetria",
            "Mediciones de un equipo guardadas por el middleware: cantidad, minimo, maximo, promedio y las ultimas "
            "mediciones de una variable en un periodo, con su unidad y su hora original. Si se sabe que maquina es, trae su ficha "
            "y compara con sus limites. Si no hay datos lo informa.",
            TelemetryArgs, query_telemetry, telemetry_guide, today=plant_today, names=lambda: [r["activo"] for r in telemetry_catalog()],
        ))
    return tools
