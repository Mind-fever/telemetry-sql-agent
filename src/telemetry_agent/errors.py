"""Errores tecnicos: el detalle va al registro con un codigo y al usuario le llega solo el codigo.

El detalle puede traer el servidor, el usuario o una ruta interna. Con el codigo se encuentra en el registro.
"""

from __future__ import annotations

import logging
import re
import secrets

logger = logging.getLogger("telemetry_agent")

# Senales de que fallo un servicio de afuera y no el agente. La evaluacion las usa para reintentar.
SERVICE_MARKS = ("503", "UNAVAILABLE", "504", "DEADLINE_EXCEEDED", "10054", "ConnectionReset", "Connection aborted",
                 "RemoteProtocolError", "getaddrinfo", "11001", "ConnectError")

_QUOTA_ID = re.compile(r"quotaId['\"]: ['\"]([^'\"]+)")
_QUOTA_VALUE = re.compile(r"quotaValue['\"]: ['\"](\d+)")


def service_mark(text: str | None) -> str | None:
    """La senal de que fallo un servicio de afuera, si hay. "1503" no es un error 503."""
    return next((m for m in SERVICE_MARKS if re.search(rf"(?<!\d){re.escape(m)}(?!\d)", text or "")), None)


class ConfigError(RuntimeError):
    """Falta algo en la configuracion. El mensaje lo escribe el codigo y nombra la variable, nunca su valor."""


def quota_scope(text: str | None) -> str | None:
    """Que limite de la capa gratuita se alcanzo: "day", "minute", o None si no es un error de cuota.

    Gemini lo informa en el campo quotaId del error, por ejemplo
    GenerateRequestsPerDayPerProjectPerModel-FreeTier.
    """
    if not text or not re.search(r"(?<!\d)429(?!\d)|RESOURCE_EXHAUSTED|[qQ]uota", text):
        return None
    return "day" if "PerDay" in text else "minute"


def report(exc: Exception) -> tuple[str, bool]:
    """Anota el error completo y devuelve (texto que se puede mostrar, es_error_de_cuota)."""
    code = "".join(secrets.choice("bcdfghjkmnpqrstvwxz") for _ in range(8))  # sin cifras: "a429bc10" pareceria un error 429
    logger.error("[%s] %s", code, exc, exc_info=exc)
    text = str(exc)
    if quota_scope(text):
        ids, values = _QUOTA_ID.findall(text), _QUOTA_VALUE.findall(text)
        pick = next((i for i, q in enumerate(ids) if "PerDay" in q), 0)
        limit = " [cuota: PerDay]" if quota_scope(text) == "day" else ""
        if ids:
            limit = f" [cuota: {ids[pick]}" + (f", limite {values[pick]}" if pick < len(values) else "") + "]"
        return f"429, limite de uso del modelo{limit} (codigo {code})", True
    if isinstance(exc, ConfigError):
        return f"{exc} (codigo {code})", False
    mark = service_mark(text)
    return " ".join(filter(None, (exc.__class__.__name__, mark, f"(codigo {code})"))), False
