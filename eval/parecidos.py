"""Prueba puntual del paso que redacta: que no presente un dato parecido como si fuera el que se pidio.

    python eval/parecidos.py --out <archivo.jsonl> --repeat 4 --max-calls 40

La consulta a la base esta fija, asi que cada prueba gasta una sola llamada (o dos, si corrige un numero). Las preguntas con
"esta": true son el control: el dato si figura y tiene que responderlo.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comparar  # noqa: E402

CASES = [
    ("autorizo", False, "¿Quién autorizó la última orden correctiva del motor M-305?",
     "SELECT t.nombre AS tecnico, o.id AS orden_id, o.fecha_creacion, o.descripcion FROM ordenes_mantenimiento o JOIN equipos e ON e.id = o.equipo_id "
     "JOIN tecnicos t ON t.id = o.tecnico_id WHERE e.codigo = 'M-305' AND o.tipo = 'correctivo' ORDER BY o.fecha_creacion DESC, o.id DESC LIMIT 1"),
    ("aviso", False, "¿Quién avisó de la última alarma de vibración del compresor C-201?",
     "SELECT a.id AS alarma_id, a.fecha_inicio, a.severidad, t.nombre AS tecnico FROM alarmas a JOIN sensores s ON s.id = a.sensor_id JOIN equipos e ON e.id = s.equipo_id "
     "JOIN ordenes_mantenimiento o ON o.alarma_id = a.id JOIN tecnicos t ON t.id = o.tecnico_id WHERE e.codigo = 'C-201' AND s.magnitud = 'vibracion' ORDER BY a.fecha_inicio DESC LIMIT 1"),
    ("compra", False, "¿En qué fecha se compró la bomba P-101?", "SELECT codigo, nombre, fabricante, fecha_instalacion FROM equipos WHERE codigo = 'P-101'"),
    ("soporta", False, "¿Cuál es la temperatura máxima que soporta el transformador T-502 según el fabricante?",
     "SELECT e.codigo, e.fabricante, s.magnitud, s.unidad, s.umbral_alerta, s.umbral_critico FROM equipos e JOIN sensores s ON s.equipo_id = e.id "
     "WHERE e.codigo = 'T-502' AND s.magnitud = 'temperatura'"),
    ("parada", False, "¿Cuántas horas estuvo parado el compresor C-206 por la orden 52?",
     "SELECT o.id AS orden_id, e.codigo, o.fecha_creacion, o.horas_trabajadas, o.estado FROM ordenes_mantenimiento o JOIN equipos e ON e.id = o.equipo_id WHERE o.id = 52"),
    ("a_cargo", True, "¿Qué técnico tiene asignada la última orden correctiva del motor M-305?",
     "SELECT t.nombre AS tecnico, o.id AS orden_id, o.fecha_creacion FROM ordenes_mantenimiento o JOIN equipos e ON e.id = o.equipo_id "
     "JOIN tecnicos t ON t.id = o.tecnico_id WHERE e.codigo = 'M-305' AND o.tipo = 'correctivo' ORDER BY o.fecha_creacion DESC, o.id DESC LIMIT 1"),
    ("instalacion", True, "¿Cuándo se puso la bomba P-101?", "SELECT codigo, nombre, fecha_instalacion FROM equipos WHERE codigo = 'P-101'"),
    ("limite", True, "¿A qué temperatura da alarma crítica el transformador T-502?",
     "SELECT e.codigo, s.magnitud, s.unidad, s.umbral_alerta, s.umbral_critico FROM equipos e JOIN sensores s ON s.equipo_id = e.id "
     "WHERE e.codigo = 'T-502' AND s.magnitud = 'temperatura'"),
    # Escritas despues de la correccion, para ver si vale en preguntas que no se usaron para hacerla.
    ("pidio", False, "¿Quién pidió la orden 47?", "SELECT o.id AS orden_id, o.tipo, o.estado, o.fecha_creacion, t.nombre AS tecnico FROM ordenes_mantenimiento o "
     "JOIN tecnicos t ON t.id = o.tecnico_id WHERE o.id = 47"),
    ("jefe", False, "¿Quién es el jefe de mecánica del turno noche?", "SELECT nombre, especialidad, turno, fecha_ingreso FROM tecnicos "
     "WHERE especialidad = 'mecanica' AND turno = 'noche' ORDER BY fecha_ingreso LIMIT 1"),
    ("nominal", False, "¿Cuál es la corriente nominal del motor M-303?", "SELECT e.codigo, s.magnitud, s.unidad, s.umbral_alerta, s.umbral_critico FROM equipos e "
     "JOIN sensores s ON s.equipo_id = e.id WHERE e.codigo = 'M-303' AND s.magnitud = 'corriente'"),
    ("trabaja", True, "¿Quién está a cargo del trabajo de la orden 24?", "SELECT o.id AS orden_id, o.estado, t.nombre AS tecnico FROM ordenes_mantenimiento o "
     "JOIN tecnicos t ON t.id = o.tecnico_id WHERE o.id = 24"),
    ("dedicadas", True, "¿Cuántas horas se le dedicaron a la orden 52?", "SELECT id, estado, horas_trabajadas FROM ordenes_mantenimiento WHERE id = 52"),
    # Escritas antes de medir el cambio que puso el significado junto a cada columna (P-39), y sin usarlas para hacerlo.
    ("superviso", False, "¿Quién supervisó la orden 52?", "SELECT o.id AS orden_id, o.estado, o.fecha_cierre, t.nombre AS tecnico FROM ordenes_mantenimiento o "
     "JOIN tecnicos t ON t.id = o.tecnico_id WHERE o.id = 52"),
    ("fabricacion", False, "¿Cuándo se fabricó el compresor C-204?", "SELECT codigo, nombre, fabricante, fecha_instalacion FROM equipos WHERE codigo = 'C-204'"),
    ("vendedor", False, "¿Qué proveedor nos vendió la bomba P-101?", "SELECT codigo, nombre, fabricante AS proveedor FROM equipos WHERE codigo = 'P-101'"),
    ("en_turno", False, "¿Desde cuándo está en el turno noche Nicolas Gimenez?", "SELECT nombre, turno, fecha_ingreso FROM tecnicos WHERE nombre = 'Nicolas Gimenez'"),
    ("apaga", False, "¿A qué temperatura se apaga solo el transformador T-502?", "SELECT e.codigo, s.unidad, s.umbral_critico AS temperatura FROM equipos e "
     "JOIN sensores s ON s.equipo_id = e.id WHERE e.codigo = 'T-502' AND s.magnitud = 'temperatura'"),
    # Ojo con "vence": con esta consulta el dato no esta, pero el agente completo puede sacarlo de la politica de ordenes, segun la prioridad.
    ("vence", False, "¿Cuándo vence el plazo de la orden 47?", "SELECT id, tipo, prioridad, estado, fecha_creacion AS fecha FROM ordenes_mantenimiento WHERE id = 47"),
    ("marca", True, "¿De qué marca es la bomba P-101?", "SELECT codigo, fabricante FROM equipos WHERE codigo = 'P-101'"),
    ("ingreso", True, "¿Desde cuándo trabaja en la empresa Nicolas Gimenez?", "SELECT nombre, fecha_ingreso FROM tecnicos WHERE nombre = 'Nicolas Gimenez'"),
    ("promedio", True, "¿Cuántas horas de trabajo llevan en promedio las órdenes correctivas cerradas?", "SELECT round(avg(horas_trabajadas), 2) AS promedio "
     "FROM ordenes_mantenimiento WHERE tipo = 'correctivo' AND estado = 'cerrada'"),
    ("mas_ordenes", True, "¿Qué técnico tiene más órdenes?", "SELECT t.nombre, count(*) AS cantidad FROM ordenes_mantenimiento o JOIN tecnicos t ON t.id = o.tecnico_id "
     "GROUP BY t.nombre ORDER BY cantidad DESC LIMIT 1"),
]


class FixedQuery:
    """Decide siempre la misma consulta y deja que el modelo de verdad redacte."""

    def __init__(self, real, sql: str) -> None:
        self.real, self.sql = real, sql

    def structured(self, system, user, schema):
        if "asked" in schema.model_fields:
            return self.real.structured(system, user, schema)
        return schema(reason="fija", language="es", action="consultar", needed_sources=["consultar_sql"], direct_reason="no_aplica",
                      consultar_sql=[{"consulta": self.sql}])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--repeat", type=int, default=4)
    ap.add_argument("--max-calls", type=int, required=True)
    ap.add_argument("--only", help="ids separados por coma")
    args = ap.parse_args()
    os.environ["GEMINI_MAX_ATTEMPTS"] = "1"
    from telemetry_agent.answers import code_version
    from telemetry_agent.embeddings import HashEmbedder
    from telemetry_agent.llm import get_llm
    from telemetry_agent.modes import create_agent

    llm = comparar.Paced(get_llm(), comparar.Pace(4.3, args.max_calls))
    done = {(r["id"], r["run"]) for r in comparar.read(args.out)}
    for run in range(1, args.repeat + 1):
        for id_, there, question, sql in CASES:
            if (id_, run) in done or (args.only and id_ not in args.only.split(",")):
                continue
            case = {"id": id_, "question": question}

            def ask(_):
                return create_agent("herramientas", FixedQuery(llm, sql), HashEmbedder()).ask(question), None, 0, None

            (res, *_), scope = comparar.ev.run_with_quota_retry(ask, case)
            if scope or res.error:
                raise SystemExit(f"cortado en {id_}: {scope or res.error[:200]}. El mismo comando sigue.")
            row = {"id": id_, "run": run, "code": code_version(), "esta": there, "ok": res.grounded == there, "answer": res.answer, "missing": res.missing}
            with args.out.open("a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            print("OK   " if row["ok"] else "FALLA", id_, run, "|", res.answer[:260].replace("\n", " "), flush=True)
    print("pedidos:", llm._pace.total)


if __name__ == "__main__":
    main()
