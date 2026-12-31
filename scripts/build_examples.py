"""Responde los ejemplos de la pantalla y los guarda, para que anden aunque se agote el cupo de Gemini.

Hay que correrlo antes de publicar si cambio el agente, el modelo, los datos o los manuales. Gasta unas 12 llamadas.

Uso: python scripts/build_examples.py            responde y guarda
     python scripts/build_examples.py --check    solo dice si lo guardado sigue valiendo (sin llamadas)
"""

from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "app")]

from ejemplos import EXAMPLES, SAVED  # noqa: E402

from telemetry_agent.answers import fingerprint  # noqa: E402


def main() -> None:
    mark = fingerprint()
    if "--check" in sys.argv:
        saved = json.loads(SAVED.read_text(encoding="utf-8")) if SAVED.exists() else {"huella": None, "respuestas": []}
        ok = saved["huella"] == mark and {r["pregunta"] for r in saved["respuestas"]} == set(EXAMPLES)
        print("Los ejemplos guardados valen." if ok else "Los ejemplos guardados no valen: correr scripts/build_examples.py.")
        sys.exit(0 if ok else 1)

    from telemetry_agent.modes import create_agent

    agent, out = create_agent("herramientas"), []
    for question in EXAMPLES:
        res = agent.ask(question, uuid.uuid4().hex)
        if res.error or not (res.grounded or res.refused):
            raise SystemExit(f"No se guardo nada: fallo '{question}': {res.error or res.answer}")
        print(f"\n{question}\n  {res.answer}")
        out.append({"pregunta": question, "respuesta": res.model_dump(mode="json")})
    SAVED.write_text(json.dumps({"huella": mark, "respuestas": out}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"\nGuardado en {SAVED.relative_to(ROOT)}. Revisar las respuestas antes de publicar.")


if __name__ == "__main__":
    main()
