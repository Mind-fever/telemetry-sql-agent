"""Validador de SQL (principio I de la constitucion: solo lectura).

Es la primera de varias capas. Las otras estan en la base: el rol agent_ro solo tiene SELECT,
la transaccion es de solo lectura y hay un timeout. Si este validador tuviera un hueco, esas
capas siguen impidiendo escribir.
"""

from __future__ import annotations

from dataclasses import dataclass

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError

from .config import ALLOWED_TABLES

# Tipos de nodo que indican escritura, cambio de estructura o comandos del servidor.
FORBIDDEN_NODES: tuple[type, ...] = tuple(
    t for t in (
        getattr(exp, name, None)
        for name in (
            "Insert", "Update", "Delete", "Drop", "Create", "Alter", "AlterTable", "Merge",
            "TruncateTable", "Command", "Copy", "Grant", "Revoke", "Set", "Use", "Transaction",
            "Commit", "Rollback", "Into", "Lock", "Analyze", "Pragma", "Kill", "Execute",
        )
    ) if t is not None
)

# Solo se ejecutan las funciones de esta lista: con una de prohibidas siempre puede faltar una (P-12).
# Son nombres de sqlglot, que no siempre coinciden con los de PostgreSQL. Las que no conoce van en ALLOWED_BY_NAME.
ALLOWED_FUNCTIONS: tuple[type, ...] = tuple(
    getattr(exp, name)
    for name in (
        # condiciones y conversiones
        "And", "Or", "Xor", "Case", "If", "Cast", "Exists", "Coalesce", "Nullif", "Greatest", "Least", "Any", "All",
        # cuentas y resumenes
        "Count", "CountIf", "Sum", "Avg", "Min", "Max", "Stddev", "StddevPop", "StddevSamp", "Variance", "VariancePop",
        "Corr", "PercentileCont", "PercentileDisc", "Mode", "LogicalAnd", "LogicalOr", "GroupConcat", "ArrayAgg",
        "Abs", "Ceil", "Floor", "Round", "Trunc", "Mod", "Sign", "Sqrt", "Pow", "AnyValue", "Grouping", "JSONArrayAgg",
        # posiciones
        "RowNumber", "Rank", "DenseRank", "PercentRank", "CumeDist", "Ntile", "Lag", "Lead", "FirstValue", "LastValue", "NthValue",
        # fechas. Las del reloj del servidor se rechazan despues, con un motivo mas claro
        "Extract", "DateTrunc", "TimestampTrunc", "DateBin", "TimeToStr", "StrToDate", "StrToTime", "JustifyDays",
        "JustifyHours", "JustifyInterval", "MakeInterval", "Date", "UnixToTime", "TimestampFromParts",
        "GenerateSeries", "ExplodingGenerateSeries", "CurrentDate", "CurrentTime", "CurrentTimestamp", "Localtime", "Localtimestamp",
        # texto
        "Lower", "Upper", "Initcap", "Trim", "Length", "Substring", "Left", "Right", "Replace", "SplitPart", "StrPosition",
        "Concat", "ConcatWs", "RegexpLike", "RegexpILike", "RegexpReplace",
        # listas
        "Array", "Unnest", "ArraySize", "ArrayToString",
    )
    if hasattr(exp, name)
)
ALLOWED_BY_NAME = {"age", "make_date", "make_timestamptz", "timezone", "every", "date_part", "to_char", "to_date", "btrim", "ltrim", "rtrim", "cardinality",
                   "array_length", "now", "clock_timestamp", "statement_timestamp", "transaction_timestamp", "timeofday"}
# Tipos a los que se puede convertir. Otros, como los del catalogo ("::regclass") permiten averiguar que hay en el servidor.
ALLOWED_TYPES = {
    "SMALLINT", "INT", "BIGINT", "DECIMAL", "FLOAT", "DOUBLE", "BOOLEAN", "TEXT", "VARCHAR", "CHAR", "DATE", "TIME", "TIMETZ",
    "TIMESTAMP", "TIMESTAMPTZ", "INTERVAL", "ARRAY", "JSON", "JSONB",
}
# PostgreSQL los toma como el usuario de la conexion aunque se escriban como una columna.
SESSION_NAMES = {"user", "current_role", "system_user", "session_user", "current_user", "current_catalog"}


def _key(identifier: exp.Expression | None) -> str:
    """El nombre como lo lee PostgreSQL: sin comillas va en minuscula y con comillas queda igual. "Pg_roles" no es pg_roles."""
    if not isinstance(identifier, exp.Identifier):
        return ""
    return identifier.this if identifier.quoted else identifier.this.lower()


def _cte_key(cte: exp.CTE) -> str:
    alias = cte.args.get("alias")
    return _key(alias.this) if alias else ""


def _is_cte(table: exp.Table) -> bool:
    """True si el nombre se refiere a un WITH visible desde ahi, y no a una tabla de verdad.

    En "with x as (select * from x) select * from x", la x de adentro es la tabla: un WITH comun no se ve
    a si mismo ni ve a los que vienen despues.
    """
    name, node = _key(table.this), table
    while node.parent is not None:
        if isinstance(node, exp.CTE) and isinstance(node.parent, exp.With):
            group = node.parent
            siblings = group.expressions
            if not group.recursive:
                siblings = siblings[:next(i for i, c in enumerate(siblings) if c is node)]
            if any(_cte_key(c) == name for c in siblings):
                return True
            node = group.parent  # la consulta duena de este WITH: ya se reviso
            continue
        node = node.parent
        group = next((v for v in node.args.values() if isinstance(v, exp.With)), None)
        if group is not None and any(_cte_key(c) == name for c in group.expressions):
            return True
    return False


@dataclass
class GuardResult:
    ok: bool
    reason: str = ""
    # "not_read_only": el pedido intenta escribir o cambiar estructura (se rechaza, no se reintenta)
    # "invalid": consulta mal formada o fuera de las reglas (el modelo puede corregirla)
    kind: str = ""
    sql: str = ""


def validate_sql(query: str, allowed: tuple[str, ...] = ALLOWED_TABLES) -> GuardResult:
    text = (query or "").strip().rstrip(";").strip()
    if not text:
        return GuardResult(False, "La consulta esta vacia.", "invalid")

    try:
        statements = sqlglot.parse(text, read="postgres")
    except ParseError as exc:
        return GuardResult(False, f"No se pudo interpretar la consulta: {exc}", "invalid")

    statements = [s for s in statements if s is not None]
    if len(statements) != 1:
        return GuardResult(False, "Se permite una sola sentencia por consulta.", "invalid")
    tree = statements[0]

    for node in tree.walk():
        if isinstance(node, FORBIDDEN_NODES):
            return GuardResult(False, "Solo se permiten consultas de lectura (SELECT).", "not_read_only")

    if not isinstance(tree, (exp.Select, exp.Union, exp.Except, exp.Intersect, exp.Subquery)):
        return GuardResult(False, "Solo se permiten consultas de lectura (SELECT).", "not_read_only")

    for table in tree.find_all(exp.Table):
        name = _key(table.this)
        if table.args.get("db") or table.args.get("catalog"):
            return GuardResult(False, f"No se permite el esquema explicito en la tabla '{table.sql()}'.", "invalid")
        if isinstance(table.this, exp.Func):  # "from generate_series(...)": se revisa abajo, como cualquier funcion
            continue
        if _is_cte(table):
            continue
        if name not in allowed:
            return GuardResult(
                False,
                f"La tabla '{table.name}' no esta permitida. Tablas disponibles: {', '.join(allowed)}.",
                "invalid",
            )

    for func in tree.find_all(exp.Func):
        if isinstance(func, exp.Anonymous):
            name, allowed_func = func.name.lower(), func.name.lower() in ALLOWED_BY_NAME
        else:
            name, allowed_func = func.sql_name().lower(), type(func) in ALLOWED_FUNCTIONS
        if not allowed_func:
            return GuardResult(False, f"La funcion '{name}' no esta permitida. Escribilo con funciones comunes de fechas, texto "
                               "y resumen.", "invalid")

    for kind in tree.find_all(exp.DataType):
        if getattr(kind.this, "name", "") not in ALLOWED_TYPES:
            return GuardResult(False, f"No se puede convertir al tipo '{kind.sql(dialect='postgres').lower()}'.", "invalid")

    for column in tree.find_all(exp.Column):
        if not column.table and _key(column.this) in SESSION_NAMES and not column.this.quoted:
            return GuardResult(False, f"No existe la columna '{column.name}'.", "invalid")

    return GuardResult(True, "", "", text)
