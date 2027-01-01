"""Que es cada columna que devuelve un SQL, segun los COMMENT ON de la base y no segun el nombre que le puso el modelo.

En "select t.nombre as tecnico", el nombre no dice que papel tiene esa persona. Lo dice la clave con la que se unio la tabla:
ordenes_mantenimiento.tecnico_id es el tecnico asignado. Aca se juntan las dos cosas. Lo que no se puede seguir no se muestra.
"""

from __future__ import annotations

from sqlglot import exp, parse_one

Comments = dict[tuple[str, str], str]  # (tabla, columna) -> texto; (tabla, "") -> que es la tabla
MAX_DEPTH = 6


def _first_select(query: exp.Expression | None) -> exp.Select | None:
    """En un UNION, los nombres y el sentido de las columnas los da la primera parte."""
    while isinstance(query, (exp.Subquery, exp.SetOperation)):
        query = query.this
    return query if isinstance(query, exp.Select) else None


def _sources(select: exp.Select, ctes: dict[str, exp.Select | None]) -> dict[str, str | exp.Select | None]:
    """De donde salen las filas: {alias: nombre de la tabla, o la consulta interna}."""
    origin = select.args.get("from_") or select.args.get("from")
    nodes = ([origin.this] if origin else []) + [j.this for j in select.args.get("joins") or []]
    out: dict[str, str | exp.Select | None] = {}
    for node in nodes:
        if isinstance(node, exp.Table):
            name = node.name.lower()
            out[node.alias_or_name.lower()] = ctes[name] if name in ctes else name
        else:
            out[node.alias_or_name.lower()] = _first_select(node)
    return out


class _Reader:
    def __init__(self, tree: exp.Expression, comments: Comments) -> None:
        self.comments = comments
        self.ctes = {c.alias.lower(): _first_select(c.this) for c in tree.find_all(exp.CTE)}

    def _has(self, source: str | exp.Select | None, column: str) -> bool:
        if isinstance(source, str):
            return (source, column) in self.comments
        return source is not None and any(p.alias_or_name.lower() == column for p in source.selects)

    def _role(self, select: exp.Select, sources: dict, alias: str) -> str:
        """El papel de la tabla en la consulta: la clave foranea con la que se unio."""
        for eq in select.find_all(exp.EQ):
            if eq.parent_select is not select or not isinstance(eq.this, exp.Column) or not isinstance(eq.expression, exp.Column):
                continue
            for mine, other in ((eq.this, eq.expression), (eq.expression, eq.this)):
                table, key = sources.get(other.table.lower()), other.name.lower()
                if mine.table.lower() == alias and mine.name.lower() == "id" and key != "id" and isinstance(table, str) \
                        and (table, key) in self.comments:
                    return f" En esta consulta es: {self.comments[table, key]} Sale de {table}.{key}."
        return ""

    def column(self, select: exp.Select, name: str, alias: str = "", depth: int = 0) -> str:
        sources = _sources(select, self.ctes)
        owners = [alias] if alias in sources else [a for a, s in sources.items() if self._has(s, name)] if not alias else []
        if len(owners) != 1 or depth > MAX_DEPTH:
            return ""
        source = sources[owners[0]]
        if isinstance(source, str):
            if (source, name) not in self.comments:
                return ""
            table = self.comments.get((source, ""), "")
            return f"{self.comments[source, name]} Tabla {source}: {table}".rstrip(": ") + self._role(select, sources, owners[0])
        inner = next((p for p in source.selects if p.alias_or_name.lower() == name), None) if source is not None else None
        return self.projection(source, inner, depth + 1) if inner is not None else ""

    def projection(self, select: exp.Select, node: exp.Expression, depth: int = 0) -> str:
        node = node.unalias()
        if isinstance(node, exp.Column):
            return self.column(select, node.name.lower(), node.table.lower(), depth)
        if node.find(exp.Query):
            return ""  # una subconsulta tiene sus propias tablas
        parts = {c.sql(dialect="postgres"): self.column(select, c.name.lower(), c.table.lower(), depth) for c in node.find_all(exp.Column)}
        used = "; ".join(f"{c}: {text}" for c, text in parts.items() if text)
        return f"Cuenta: {node.sql(dialect='postgres')}." + (f" Usa {used}" if used else "")


def column_meanings(query: str, columns: list[str], comments: Comments) -> dict[str, str]:
    """{columna del resultado: que es}. `columns` son los nombres que devolvio la base, en orden."""
    tree = parse_one(query, read="postgres")
    select = _first_select(tree)
    if select is None:
        return {}
    reader = _Reader(tree, comments)
    exact = len(select.selects) == len(columns) and not any(p.is_star and not p.find(exp.Func) for p in select.selects)
    out = {}
    for i, name in enumerate(columns):
        text = reader.projection(select, select.selects[i]) if exact else reader.column(select, name.lower())
        if text:
            out[name] = text
    for table in {t for t, _ in comments}:  # que es cada tabla se explica una sola vez
        full, seen = f" Tabla {table}: {comments.get((table, ''), '')}", False
        for name, text in out.items():
            if full in text:
                out[name] = text.replace(full, f" Tabla {table}.") if seen else text
                seen = True
    return out
