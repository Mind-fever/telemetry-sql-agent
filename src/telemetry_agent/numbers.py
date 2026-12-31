"""Control de los numeros de una respuesta: cada uno tiene que estar en la evidencia.

No detecta una consulta mal hecha: si el numero salio de la base, figura en la evidencia. Para eso se muestra el periodo.
Tampoco un numero equivocado que por casualidad coincida con otro de la evidencia.
"""

from __future__ import annotations

import re
from datetime import date, timedelta

_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
_IN_ANSWER = re.compile(r"(?<![^\W\d_])\d+(?:[.,]\d+)*")  # el 2 de "CO2" es parte de un nombre
_THOUSANDS = re.compile(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d{1,3}(?:,\d{3})+(?:\.\d+)?")
_DATE = re.compile(r"(\d{4})-(\d\d)-(\d\d)")
_HOUR = re.compile(r"(?<!\d)(\d\d):\d\d")
_LIST_MARK = re.compile(r"^\s*\d+[.)]\s", re.MULTILINE)  # "1. ", "2) ": numeran una lista


def _readings(token: str) -> list[list[tuple[float, int]]]:
    """Las formas de leer un texto con cifras. Cada una es una lista de (valor, decimales escritos).

    "2.500" es dos mil quinientos o dos y medio; "30.9.2026" y "3,7,12" son tres numeros.
    """
    ways = []
    if _THOUSANDS.fullmatch(token):
        separator = "." if re.match(r"\d+\.", token) else ","
        text = token.replace(separator, "").replace(",", ".")
        ways.append([(float(text), len(text.partition(".")[2]))])
    parts = re.split("[.,]", token)
    if len(parts) <= 2:
        ways.append([(float(token.replace(",", ".")), len(parts[1]) if len(parts) == 2 else 0)])
    else:
        ways.append([(float(p), 0) for p in parts])
    return ways


def _known(evidence: str) -> set[float]:
    known: set[float] = set()
    for token in _NUMBER.findall(evidence):
        known |= {value for way in _readings(token) for value, _ in way}
        if "," in token:  # una lista armada con string_agg
            known |= {value for piece in token.split(",") for way in _readings(piece) for value, _ in way}
    for y, m, d in _DATE.findall(evidence):  # "antes del 1 de septiembre" se cuenta como "hasta el 31 de agosto"
        try:
            before = date(int(y), int(m), int(d)) - timedelta(days=1)
        except (ValueError, OverflowError):
            continue
        known |= {float(before.year), float(before.month), float(before.day)}
    hours = {int(h) for h in _HOUR.findall(evidence)}
    return known | {float(h - 12) for h in hours if h > 12} | ({12.0} if 0 in hours else set())  # 18:00 es 6 PM


def unsupported_numbers(answer: str, evidence: str) -> list[str]:
    """Los numeros de la respuesta que no aparecen en la evidencia, tampoco redondeados."""
    known = _known(evidence)

    def found(value: float, decimals: int) -> bool:
        margin = 0.5 * 10 ** -decimals + 1e-9
        return any(abs(value - k) <= margin for k in known)

    text, missing = _LIST_MARK.sub("", answer), []
    for match in _IN_ANSWER.finditer(text):
        ways = _readings(match.group())
        if re.match(r"\s?(%|por ?ciento|percent)", text[match.end():]):  # 0.4 en la evidencia es el 40 %
            ways += [[(v / 100, d + 2) for v, d in way] for way in ways]
        if not any(all(found(v, d) for v, d in way) for way in ways):
            missing.append(match.group())
    return list(dict.fromkeys(missing))
