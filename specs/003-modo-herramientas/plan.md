# Implementation Plan: Modo con herramientas y servidor MCP

**Branch**: `003-modo-herramientas` | **Date**: 2026-12-28 | **Spec**: [spec.md](spec.md)

## Summary

Una lista de herramientas (`tools.py`) usada por un grafo nuevo (`tool_graph.py`) y por un servidor MCP
(`mcp_server.py`). El grafo actual (`graph.py`) no se toca.

## Technical Context

Python 3.13, LangGraph 1.2.14, psycopg 3 y pydantic, como hasta ahora. Se suma `mcp==2.4.1`, el SDK oficial.
Pruebas con pytest, `FakeLLM` y `HashEmbedder`.

## Decisiones

- **D1. La elección usa salida estructurada, no las llamadas a funciones de Gemini.** El formato tiene un
  campo por herramienta con la lista de llamadas, más `action` y `reason`. Motivo: "no elegí ninguna" es un
  valor explícito con su motivo, y no la ausencia de una llamada. Además usa la interfaz `LLM` que ya existe,
  así el proveedor sigue aislado y `FakeLLM` sirve igual.
- **D2. Elegir y redactar son nodos distintos.** Cuesta una llamada más que un bucle único, pero la decisión se
  puede probar y mostrar sola (principio III).
- **D3. Se vuelve a elegir solo si algo falló o si el modelo avisó que necesita ver el resultado.** Así una
  pregunta común usa dos llamadas de chat.
- **D4. El servidor MCP no tiene lógica.** Valida con el mismo modelo de pydantic y llama a la misma función.
- **D5. `hora_ns` va como texto.** Un cliente en JavaScript redondea los enteros de 19 cifras.

## Constitution Check

| Principio | Estado |
|---|---|
| I. Solo lectura | Cumple: mismo validador, rol, transacción y límites. La herramienta de telemetría usa SQL fijo con parámetros validados |
| II. Fundadas en fuentes | Cumple: `sources` y `data_sources`; sin evidencia no se redacta |
| III. Decisión explícita | Cumple: nodo `choose` y registro en `decisions` y `tool_calls` |
| IV. Reproducible | Cumple: dependencia fijada y variables en `.env.example` |
| V. Evaluación | Mismos casos de evaluación, más pruebas automáticas. LangGraph deja la traza en LangSmith si está activado. En las corridas de esta noche estuvo apagado a propósito: no se envían datos afuera |
| VI. Simplicidad | Una dependencia nueva, `mcp`, que resuelve la historia 2 |

Sin conflictos: no hace falta una excepción ni una enmienda.
