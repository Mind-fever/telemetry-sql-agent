"""Respuestas guardadas: una pregunta repetida se contesta sin llamar al modelo.

Solo vale para la primera pregunta de una conversacion (las de seguimiento dependen de lo anterior) y mientras no cambien
los datos, los manuales, el codigo ni el modelo: todo eso entra en la huella. Los ejemplos de la pantalla vienen ya
respondidos en un archivo que arma scripts/build_examples.py, asi andan aunque se agote el cupo.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from collections import OrderedDict
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .config import get_settings
from .db import run_readonly
from .errors import logger
from .models import AgentResponse

MAX_ANSWERS = 500
FINGERPRINT_SECONDS = 600  # cada cuanto se vuelve a mirar si cambiaron los datos

# Las lecturas no se modifican una vez cargadas: alcanza con cuantas son y la ultima. El resto se compara entero.
_DATA_SQL = """
select (select count(*) || ' ' || max(fecha_hora) || ' ' || sum(valor) from lecturas) as lecturas,
       (select md5(string_agg(t::text, '|' order by id)) from alarmas t) as alarmas,
       (select md5(string_agg(t::text, '|' order by id)) from ordenes_mantenimiento t) as ordenes,
       (select md5(string_agg(t::text, '|' order by id)) from equipos t) as equipos,
       (select md5(string_agg(t::text, '|' order by id)) from sensores t) as sensores,
       (select md5(string_agg(t::text, '|' order by id)) from tecnicos t) as tecnicos,
       (select md5(string_agg(t::text, '|' order by id)) from areas t) as areas,
       (select md5(string_agg(archivo || pagina || texto, '|' order by id)) from doc_chunks) as manuales"""


def code_version() -> str:
    """Huella del codigo del agente, con los prompts."""
    digest = hashlib.sha256()
    for path in sorted(Path(__file__).parent.glob("*.py")):
        digest.update(path.name.encode() + path.read_bytes().replace(b"\r\n", b"\n"))
    return digest.hexdigest()[:10]


def fingerprint() -> str:
    data = json.dumps(run_readonly(_DATA_SQL).rows[0], sort_keys=True, default=str)
    s = get_settings()
    parts = [code_version(), s.gemini_model, s.embedding_model, str(s.telemetry_connected), str(s.sql_max_rows), data]
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()[:16]


def _key(question: str) -> str:
    """Iguala espacios, mayusculas y signos de los extremos. No toca tildes ni palabras: podrian cambiar el sentido."""
    return re.sub(r"\s+", " ", question).strip(" ¿?¡!.").lower()


class CachedAgent:
    """Mismo uso que ToolAgent. Lo usa la app publica; la evaluacion no, porque mediria respuestas guardadas."""

    def __init__(self, agent: Any, examples: Path | None = None, *, current: Callable[[], str] = fingerprint) -> None:
        self.agent, self._current = agent, current
        self._answers: OrderedDict[tuple[str, str], AgentResponse] = OrderedDict()
        self._mark: tuple[float, str] | None = None
        self._examples: str | None = None  # la huella con la que se respondieron
        if examples and examples.exists():
            saved = json.loads(examples.read_text(encoding="utf-8"))
            self._examples = saved["huella"] if saved["respuestas"] else None
            for item in saved["respuestas"]:
                self._answers[(saved["huella"], _key(item["pregunta"]))] = AgentResponse(**item["respuesta"])

    def _fingerprint(self) -> str | None:
        """None si no se puede leer la base: sin saber si los datos cambiaron, no se usa nada guardado."""
        if self._mark and time.monotonic() - self._mark[0] < FINGERPRINT_SECONDS:
            return self._mark[1]
        try:
            self._mark = (time.monotonic(), self._current())
        except Exception:  # noqa: BLE001
            logger.warning("No se pudo leer la huella de los datos: no se usan respuestas guardadas.", exc_info=True)
            return None
        return self._mark[1]

    def has_examples(self) -> bool:
        """True si los ejemplos guardados siguen valiendo: solo entonces la pantalla los puede prometer."""
        return bool(self._examples) and self._examples == self._fingerprint()

    def saved(self, question: str, thread_id: str) -> AgentResponse | None:
        """La respuesta guardada, si vale. La suma a la conversacion para que se pueda repreguntar."""
        if not self.agent.is_new(thread_id) or (mark := self._fingerprint()) is None:
            return None
        found = self._answers.get((mark, _key(question)))
        if found is None:
            return None
        self.agent.remember(thread_id, question, found)
        return found.model_copy(update={"cached": True})

    def ask(self, question: str, thread_id: str = "default", **kwargs: Any) -> AgentResponse:
        if found := self.saved(question, thread_id):
            return found
        # La huella de antes de responder: si los datos cambian mientras tanto, lo guardado ya no se usa.
        mark = self._fingerprint() if self.agent.is_new(thread_id) else None
        res = self.agent.ask(question, thread_id, **kwargs)
        # Una falla o una respuesta sin respaldo puede ser pasajera: no se guarda.
        good = (res.grounded or res.refused) and not res.error and all(c.ok for c in res.tool_calls)
        if mark and good:
            self._answers[(mark, _key(question))] = res
            while len(self._answers) > MAX_ANSWERS:
                self._answers.popitem(last=False)
        return res
