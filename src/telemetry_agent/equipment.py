"""Que maquina de la planta es cada equipo con telemetria, y cuales son sus limites.

El middleware no conoce tipos de maquina: la tabla telemetria.equipos une su nombre (equipo-10) con el codigo de la
planta (M-309). La crea quien conecta los dos sistemas. Sin esa tabla no hay fichas y todo funciona igual.
"""

from __future__ import annotations

import re
from typing import Any

from .db import run_readonly

NO_CARD = ("No hay ficha de este equipo. No se sabe que tipo de maquina es ni que limites tiene: no lo supongas ni le apliques "
           "los limites que da el manual para un tipo de equipo.")

# Cuantas unidades de telemetria hay en una de la ficha.
FACTORS = {("C", "°C"): 1.0, ("bar", "kPa"): 100.0}

_REGISTRY_SQL = """
select r.activo, r.codigo, e.nombre, e.tipo, a.nombre as area, e.estado
from telemetria.equipos r
left join equipos e on e.codigo = r.codigo
left join areas a on a.id = e.area_id
order by r.activo"""

_LIMITS_SQL = """
select s.unidad, s.umbral_alerta, s.umbral_critico
from sensores s join equipos e on e.id = s.equipo_id
where e.codigo = %s and s.magnitud = %s"""


def registry() -> dict[str, dict[str, Any]] | None:
    """Los equipos registrados, por su nombre en la telemetria. None si no existe la tabla."""
    if run_readonly("select to_regclass('telemetria.equipos')::text as tabla").rows[0]["tabla"] is None:
        return None
    return {r["activo"]: r for r in run_readonly(_REGISTRY_SQL, max_rows=5_000).rows}


def _plain(name: str) -> str:
    return re.sub(r"[-_]", "", name).lower()


def find_asset(name: str, known: dict[str, dict[str, Any]] | None) -> str | None:
    """El nombre en la telemetria de un codigo de la planta. "m309" vale por "M-309". None si no esta registrado."""
    if known and name in known:
        return name
    found = [asset for asset, r in (known or {}).items() if _plain(r["codigo"]) == _plain(name)]
    return found[0] if len(found) == 1 else None


def plant_code(name: str) -> str | None:
    """El codigo del equipo de la planta con ese nombre, tenga o no telemetria."""
    rows = run_readonly("select codigo from equipos where lower(translate(codigo, '-_', '')) = %s", (_plain(name),)).rows
    return rows[0]["codigo"] if len(rows) == 1 else None


def card(asset: str, known: dict[str, dict[str, Any]] | None) -> dict[str, Any]:
    """La ficha para el resultado. Vacio si no hay registro: no se puede decir nada de ningun equipo."""
    if known is None:
        return {}
    row = known.get(asset)
    if row is None or row["tipo"] is None:  # sin registrar, o registrado con un codigo que no esta en la planta
        return {"ficha": None, "aclaracion": NO_CARD}
    return {"ficha": {k: row[k] for k in ("codigo", "nombre", "tipo", "area", "estado")}}


def level(value: float, alert: float, critical: float) -> str:
    return "critica" if value >= critical else "alerta" if value >= alert else "normal"


def compare(code: str, variable: str, unit: str, last: float, highest: float) -> dict[str, Any]:
    """Los limites de la variable en la unidad de la medicion, y que nivel alcanzan la ultima y la mas alta."""
    rows = run_readonly(_LIMITS_SQL, (code, variable)).rows
    if not rows:
        return {"limites": None, "motivo_sin_limites": f"La ficha de {code} no tiene limites de {variable}."}
    if len(rows) > 1:
        return {"limites": None, "motivo_sin_limites": f"{code} tiene mas de un sensor de {variable}: no se sabe cual corresponde."}
    sensor = rows[0]
    factor = 1.0 if sensor["unidad"] == unit else FACTORS.get((sensor["unidad"], unit))
    if factor is None:
        return {"limites": None, "motivo_sin_limites":
                f"La medicion esta en {unit} y los limites en {sensor['unidad']}: no se pueden comparar."}
    alert, critical = (round(sensor[k] * factor, 6) for k in ("umbral_alerta", "umbral_critico"))
    limits: dict[str, Any] = {"alerta": alert, "critico": critical, "unidad": unit}
    if factor != 1:
        limits["en_la_ficha"] = {"alerta": sensor["umbral_alerta"], "critico": sensor["umbral_critico"], "unidad": sensor["unidad"]}
    return {"limites": limits, "comparacion_con_los_limites": {
        "ultima_medicion": level(last, alert, critical), "maximo_del_periodo": level(highest, alert, critical)}}
