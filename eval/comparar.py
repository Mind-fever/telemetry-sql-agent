"""Compara los modos del agente con Gemini real, cuidando la cuota gratuita.

    python eval/comparar.py correr --out <archivo.jsonl> --cases eval/golden.jsonl eval/nuevos_003.jsonl --max-calls 200
    python eval/comparar.py informe <archivo.jsonl> [<otro.jsonl> ...]

Usa los mismos casos y las mismas verificaciones que run_eval.py. Se diferencia en que:
- deja un tiempo minimo entre llamadas, compartido por el chat y los embeddings, y no lo cuenta en los segundos;
- guarda cada caso apenas termina: si se corta, el mismo comando sigue por los que faltan;
- no pasa de --max-calls pedidos en cada corrida, y cuenta tambien los que fallan;
- anota en cada resultado el modelo y una huella del codigo: el informe avisa si se mezclan versiones.
De cada caso y modo vale el primer resultado completo: no se repite uno que fallo para ver si mejora.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_eval as ev  # noqa: E402

SERVICE_WAIT_SECONDS = 120


class Pace:
    """Tiempo minimo entre el comienzo de una llamada y el de la siguiente, y cuenta de pedidos."""

    def __init__(self, gap: float, limit: int = 10**9) -> None:
        self.gap, self.last, self.waited, self.total = gap, 0.0, 0.0, 0
        self.limit, self.exceeded = limit, False

    def __call__(self) -> None:
        if self.total >= self.limit:  # el agente atrapa los errores: la marca le avisa a correr() que corte
            self.exceeded = True
            raise RuntimeError(f"tope propio de {self.limit} pedidos")
        wait = max(0.0, self.last + self.gap - time.monotonic())
        time.sleep(wait)
        self.waited += wait
        self.total += 1
        self.last = time.monotonic()


class Paced(ev.Counted):
    def __init__(self, real, pace: Pace) -> None:
        super().__init__(real)
        self._pace = pace

    def __getattr__(self, name: str):
        value = super().__getattr__(name)
        if not callable(value):
            return value

        def call(*args, **kwargs):
            self._pace()
            return value(*args, **kwargs)

        return call


def read(path: Path) -> list[dict]:
    """Los resultados guardados. Una ultima linea cortada a la mitad se ignora: ese caso se vuelve a correr."""
    lines = [x for x in path.read_text(encoding="utf-8").splitlines() if x] if path.exists() else []
    rows = []
    for i, line in enumerate(lines):
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            if i < len(lines) - 1:
                raise
    return rows


def correr(args) -> None:
    os.environ["GEMINI_MAX_ATTEMPTS"] = "1"  # asi una llamada es un pedido
    from telemetry_agent.db import connect_admin
    from telemetry_agent.embeddings import get_embedder
    from telemetry_agent.llm import get_llm
    from telemetry_agent.modes import create_agent

    from telemetry_agent.answers import code_version

    version, model = code_version(), ev.get_settings().gemini_model
    pace = Pace(args.gap, args.max_calls)
    llm, embedder = Paced(get_llm(), pace), Paced(get_embedder(), pace)
    agents = {m: create_agent(m, llm, embedder) for m in args.modes}
    saved = read(args.out)
    if args.out.exists():  # sin la linea cortada, si habia: lo que sigue se agrega al final
        args.out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in saved), encoding="utf-8", newline="\n")
    done = {(r["mode"], r["cases"], r["id"], r.get("run", 1)) for r in saved}
    with connect_admin() as conn:
        before = ev.table_counts(conn)
        todo = [(m, f.stem, c, ev.run_reference(conn, c["reference_sql"]) if "reference_sql" in c else None, run)
                for run in range(1, args.repeat + 1) for f in args.cases for c in ev.load_cases(f) for m in args.modes
                if (m, f.stem, c["id"], run) not in done
                and (not args.only or c["id"] in args.only.split(","))]
    stopped = None
    for n, (mode, cases_file, case, ref, run) in enumerate(todo, start=1):
        waited = [0.0]

        def ask(c):
            pace.waited = 0.0
            out = ev.ask_case(agents[mode], llm, embedder, c)
            waited[0] = pace.waited
            return out

        (resp, error, elapsed, _), scope = ev.run_with_quota_retry(ask, case)
        for _again in range(args.patience):  # saturado: no dice nada del agente, se espera y se vuelve a intentar
            if scope != "service" or pace.exceeded:
                break
            print(f"  servicio saturado en {case['id']}: espero {SERVICE_WAIT_SECONDS} s", flush=True)
            time.sleep(SERVICE_WAIT_SECONDS)
            (resp, error, elapsed, _), scope = ev.run_with_quota_retry(ask, case)
        if pace.exceeded:
            stopped = f"tope propio de {args.max_calls} pedidos en {case['id']}, que no se guarda"
            break
        if scope:
            stopped = f"{scope}: {(error or resp.error or '')[:200]}"
            break
        row = ev.result_row(case, resp, error, elapsed - waited[0], ref, (llm.calls, embedder.calls))
        with args.out.open("a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps({"mode": mode, "cases": cases_file, "run": run, "code": version, "model": model, **row}, ensure_ascii=False) + "\n")
        print(f"[{n}/{len(todo)}] {'OK   ' if row['passed'] else 'FALLA'} {mode:12s} {case['id']}", flush=True)
    with connect_admin() as conn:
        intact = ev.table_counts(conn) == before
    print(f"pedidos: {pace.total}; datos sin cambios: {intact}; " + (f"CORTADO por {stopped}" if stopped else "completo"))
    if stopped or not intact:
        sys.exit(1)


def informe(paths: list[Path]) -> str:
    rows = [r for p in paths for r in read(p)]
    out = []
    for cases in dict.fromkeys(r["cases"] for r in rows):
        modes = list(dict.fromkeys(r["mode"] for r in rows if r["cases"] == cases))
        by: dict[str, dict[str, dict]] = {m: {} for m in modes}
        for r in rows:
            if r["cases"] == cases:
                by[r["mode"]].setdefault(r["id"], r)  # vale el primero; las repeticiones van aparte
        cats = list(dict.fromkeys(r["category"] for r in rows if r["cases"] == cases))

        def ok(m, cat=None):
            got = [r for r in by[m].values() if cat in (None, r["category"])]
            return f"{sum(r['passed'] for r in got)}/{len(got)}"

        def line(name, cell):
            return f"| {name} | " + " | ".join(cell(m) for m in modes) + " |"

        out += [f"## {cases}", "", "| | " + " | ".join(modes) + " |", "|---" * (len(modes) + 1) + "|",
                line("**Aprobados**", lambda m: f"**{ok(m)}**"), *[line(c, lambda m, c=c: ok(m, c)) for c in cats],
                line("Llamadas de chat / embeddings", lambda m: f"{sum(r['llm_calls'] for r in by[m].values())} / "
                                                              f"{sum(r['embedding_calls'] for r in by[m].values())}"),
                line("Segundos por caso, mediana", lambda m: f"{statistics.median(r['seconds'] for r in by[m].values()):.1f}"), ""]
        for m in modes:
            versions = {r.get("code", "sin anotar") for r in by[m].values()}
            if len(versions) > 1:
                out += [f"**Aviso:** en {m} hay resultados de versiones distintas del código: {', '.join(sorted(versions))}.", ""]
        for m in modes:  # el modelo no responde siempre igual: una corrida sola no alcanza (P-10)
            runs: dict[str, list[bool]] = {}
            for r in rows:
                if (r["cases"], r["mode"]) == (cases, m):
                    runs.setdefault(r["id"], []).append(r["passed"])
            repeated = {k: v for k, v in runs.items() if len(v) > 1}
            if repeated:
                always = sum(all(v) for v in repeated.values())
                bad = ", ".join(f"`{k}` {sum(v)} de {len(v)}" for k, v in repeated.items() if not all(v))
                out += [f"Repetidos en {m}: {always} de {len(repeated)} casos aprobaron siempre." + (f" No siempre: {bad}." if bad else ""), ""]
        for m in modes:  # un aviso en una respuesta correcta es una falsa alarma, y el caso igual aprueba (SC-003 de la 004)
            got = [r for r in rows if (r["cases"], r["mode"]) == (cases, m)]
            warned = [r for r in got if r.get("unverified")]
            if warned:
                fine = ", ".join(f"`{r['id']}` ({', '.join(r['unverified'])})" for r in warned if r["passed"])
                out += [f"Avisos de números sin comprobar en {m}: {len(warned)} de {len(got)} respuestas." + (f" Aprobadas con aviso: {fine}." if fine else ""), ""]
        failed = [r for r in rows if r["cases"] == cases and not r["passed"]]
        out += [f"- `{r['id']}` ({r['mode']}): falla {', '.join(k for k, v in r['checks'].items() if not v)}. "
                f"Respuesta: {(r['answer'] or '')[:300]}" for r in failed] + [""]
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="what", required=True)
    run = sub.add_parser("correr")
    run.add_argument("--out", type=Path, required=True)
    run.add_argument("--cases", type=Path, nargs="+", default=[ev.GOLDEN])
    run.add_argument("--only", help="ids separados por coma")
    run.add_argument("--modes", nargs="+", choices=ev.MODES, default=list(ev.MODES))
    run.add_argument("--max-calls", type=int, required=True)
    run.add_argument("--gap", type=float, default=4.3, help="segundos entre llamadas (el limite gratuito es por minuto)")
    run.add_argument("--patience", type=int, default=8, help="cuantas veces mas insistir si el servicio esta saturado")
    run.add_argument("--repeat", type=int, default=1, help="cuantas veces correr cada caso")
    show = sub.add_parser("informe")
    show.add_argument("paths", type=Path, nargs="+")
    args = ap.parse_args()
    correr(args) if args.what == "correr" else print(informe(args.paths))


if __name__ == "__main__":
    main()
