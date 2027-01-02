"""El periodo que consulto un SQL, sacado de la propia consulta y no de lo que diga el modelo.

Busca las condiciones que comparan una columna de fecha con una fecha fija. Las cuentas ("date '2026-09-30' - interval
'10 days'") las resuelve PostgreSQL. Un periodo falso es peor que ninguno: solo se leen las condiciones que seguro se cumplen
en todas las filas (unidas por AND) y sobre columnas conocidas. Si la consulta filtra de otra forma, no se muestra nada.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import datetime, timedelta

import sqlglot
from sqlglot import exp

from .config import TIMEZONE

_DATE_TEXT = re.compile(r"^\d{4}-\d\d-\d\d(?:[ T][\d:.+ -]+Z?)?$")
_DAY_COLUMNS = {"fecha_ingreso", "fecha_instalacion", "fecha_creacion", "fecha_cierre"}  # de tipo date en db/schema.sql
_TIME_COLUMNS = {"fecha_hora", "fecha_inicio", "fecha_fin"}  # con hora
_FLIP = {">=": "<=", ">": "<", "<=": ">=", "<": ">", "=": "="}
_OPS = {exp.GTE: ">=", exp.GT: ">", exp.LTE: "<=", exp.LT: "<", exp.EQ: "="}


def _is_fixed_date(node: exp.Expression) -> bool:
    return node.find(exp.Column) is None and node.find(exp.Query) is None and any(
        lit.is_string and _DATE_TEXT.match(lit.this) for lit in node.find_all(exp.Literal))


def _filter_of(node: exp.Expression) -> exp.Expression | None:
    """El WHERE, ON o FILTER del que la condicion es parte obligatoria. None si esta bajo un OR, un CASE, una negacion..."""
    parent = node.parent
    while isinstance(parent, (exp.And, exp.Paren)):
        parent = parent.parent
    return parent if isinstance(parent, (exp.Where, exp.Join)) else None


def _aliases(tree: exp.Expression) -> dict[str, set[bool | None]]:
    """Los nombres puestos con AS: si son un dia (True), una fecha con hora (False) u otra cosa (None)."""
    out: dict[str, set[bool | None]] = {}
    for alias in tree.find_all(exp.Alias):
        out.setdefault(alias.alias.lower(), set()).add(_is_day(alias.this, {}))
    return out


def _is_day(col: exp.Expression, aliases: dict[str, set[bool | None]]) -> bool | None:
    """True si vale un dia entero, False si es un momento con hora, None si no se puede saber."""
    col = col.unnest()
    if isinstance(col, exp.AtTimeZone):
        zone = col.args.get("zone")
        if not (isinstance(zone, exp.Literal) and zone.this == TIMEZONE):
            return None  # el dia de otra zona no es el de la planta
        return _is_day(col.this, aliases)
    if isinstance(col, exp.Cast):
        inner = _is_day(col.this, aliases)
        kind = getattr(col.to.this, "name", "")
        return None if inner is None else True if kind == "DATE" else inner if kind in ("TIMESTAMP", "TIMESTAMPTZ") else None
    if not isinstance(col, exp.Column):
        return None
    name = col.name.lower()
    known = True if name in _DAY_COLUMNS else False if name in _TIME_COLUMNS else None
    if name in aliases:  # el nombre puede ser el alias o la columna: solo vale si coinciden
        kinds = aliases[name] | ({known} if known is not None else set())
        return kinds.pop() if len(kinds) == 1 else None
    return known


def _conditions(tree: exp.Expression) -> list[tuple[exp.Expression, exp.Expression, str, exp.Expression, bool]]:
    """(filtro al que pertenece, columna, operador, fecha, si es un dia), en el orden en que estan escritas."""
    found = []
    aliases = _aliases(tree)
    for node in tree.find_all(exp.GTE, exp.GT, exp.LTE, exp.LT, exp.EQ, exp.Between, bfs=False):
        place = _filter_of(node)
        if place is None:
            continue
        if isinstance(node, exp.Between):
            pairs = [(node.this, ">=", node.args["low"]), (node.this, "<=", node.args["high"])]
        else:
            left, right, op = node.this, node.expression, _OPS[type(node)]
            pairs = [(right, _FLIP[op], left)] if _is_fixed_date(left) else [(left, op, right)]
        for col, op, value in pairs:
            if _is_fixed_date(value) and (day := _is_day(col, aliases)) is not None:
                found.append((place, col, op, value, day))
    return found


def _bound(op: str, when: datetime, day: bool) -> str:
    midnight = when.time() == datetime.min.time()
    if op == "<" and midnight:
        return (when - timedelta(days=1)).date().isoformat()
    if op == ">" and day:
        return (when + timedelta(days=1)).date().isoformat()
    if midnight and (day or op == ">="):
        return when.date().isoformat()
    return when.isoformat(sep=" ", timespec="minutes")  # con la hora a la vista: "<= '2026-08-31'" corta a las 00:00


def queried_periods(query: str, evaluate: Callable[[list[str]], list[datetime]]) -> list[str]:
    """Cada periodo como "fecha_cierre: 2026-08-01 a 2026-08-31", con los dos dias incluidos."""
    tree = sqlglot.parse_one(query, read="postgres")
    conditions = _conditions(tree)
    for series in tree.find_all(exp.GenerateSeries, exp.ExplodingGenerateSeries):  # un calendario: dia por dia
        start, end = series.args.get("start"), series.args.get("end")
        if start and end and _is_fixed_date(start) and _is_fixed_date(end):
            conditions += [(series, exp.column("dias"), ">=", start, True), (series, exp.column("dias"), "<=", end, True)]
    if not conditions:
        return []
    values = evaluate([value.sql(dialect="postgres") for *_, value, _ in conditions])
    periods: list[dict] = []
    for (place, col, op, _, day), when in zip(conditions, values, strict=True):
        name = next(col.find_all(exp.Column)).name
        if isinstance(place.parent, exp.Filter):  # count(*) filter (where ...): el resto de la consulta puede no tenerlo
            name += " (en una parte)"
        key = (id(place), col.sql())
        if op == "=":
            text = when.date().isoformat() if day else when.isoformat(sep=" ", timespec="minutes")
            periods.append({"key": None, "name": name, "desde": text, "hasta": text})
            continue
        side = "desde" if op in (">=", ">") else "hasta"
        open_one = next((p for p in periods if p["key"] == key and side not in p), None)
        if open_one is None:
            periods.append(open_one := {"key": key, "name": name})
        open_one[side] = _bound(op, when, day)
    out = []
    for p in periods:
        if "desde" in p and "hasta" in p:
            text = p["desde"] if p["desde"] == p["hasta"] else f"{p['desde']} a {p['hasta']}"
        else:
            text = f"desde {p['desde']}" if "desde" in p else f"hasta {p['hasta']}"
        out.append(f"{p['name']}: {text}")
    return list(dict.fromkeys(out))
