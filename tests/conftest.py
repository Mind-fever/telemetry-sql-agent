"""Configuracion comun de las pruebas: rutas de importacion y acceso a la base si existe."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

# Ninguna prueba llama a un servicio de afuera. Va antes de importar el agente: el .env no pisa lo que ya esta definido.
os.environ["GEMINI_API_KEY"] = ""
os.environ["LANGSMITH_TRACING"] = "false"


@pytest.fixture(scope="session")
def dataset():
    import seed

    return seed.generate_dataset()


@pytest.fixture(scope="session")
def db_available() -> bool:
    """True si hay una base cargada a la que conectarse; las pruebas que la necesitan se saltean si no."""
    try:
        from telemetry_agent.db import connect_admin

        with connect_admin() as conn:
            conn.execute("select count(*) from equipos").fetchone()
        return True
    except Exception:
        if os.getenv("EXIGIR_BASE") == "true":  # en CI, saltearlas daria un aprobado falso
            raise
        return False
