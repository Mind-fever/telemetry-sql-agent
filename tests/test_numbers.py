"""Cada numero de la respuesta tiene que estar en la evidencia (P-03)."""

from __future__ import annotations

import pytest

from telemetry_agent.numbers import unsupported_numbers


@pytest.mark.parametrize("answer,evidence", [
    ("Fueron 66 alarmas.", '{"n": 66}'),
    ("Cada 2.500 horas o 4 meses.", "Cada 2500 horas, cada 4 meses"),
    ("Every 2,500 hours.", "Cada 2.500 horas"),
    ("El promedio fue 38,6 %.", '{"p": 38.5964912}'),
    ("El 39 %.", '{"p": 38.5964912}'),
    ("Del 1 al 31 de agosto de 2026.", "fecha >= '2026-08-01' and fecha < '2026-09-01'"),
    ("A las 6 PM.", "2026-09-30T18:00:00-03:00"),
    ("1. P-101\n2. P-102", "P-101, P-102"),
    ("Sin numeros.", ""),
    ("Los equipos 3, 7 y 12.", '{"ids": "3,7,12"}'),
    ("Fueron el 40 %.", '{"proporcion": 0.4}'),
    ("Es 1,2 mm/s.", '{"v": 1.15}'),
    ("El 30.9.2026.", "2026-09-30"),
    ("Medir el CO2.", ""),
    ("Son 1.234,5 horas.", '{"h": 1234.5}'),
])
def test_numbers_that_are_in_the_evidence(answer, evidence):
    assert unsupported_numbers(answer, evidence) == []


@pytest.mark.parametrize("answer,evidence,bad", [
    ("Fueron 67 alarmas.", '{"n": 66}', ["67"]),
    ("Son 66 de 171: el 38,6 %.", '{"a": 66, "b": 171}', ["38,6"]),
    ("Fueron 3,85.", '{"v": 38.5}', ["3,85"]),
    ("Fueron 385.", '{"v": 38.5}', ["385"]),
    ("Fueron 70.", '{"v": 7.0}', ["70"]),
    ("Fueron 1.71.", '{"n": 171}', ["1.71"]),
    ("Cuesta 1.250 dolares y 1.250 pesos.", "P-101", ["1.250"]),
])
def test_numbers_that_are_not(answer, evidence, bad):
    assert unsupported_numbers(answer, evidence) == bad
