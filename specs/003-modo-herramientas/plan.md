# Implementation Plan: Modo con herramientas y servidor MCP

**Branch**: `003-modo-herramientas` | **Date**: 2026-12-28 | **Spec**: [spec.md](spec.md)

## Summary

Una lista de herramientas (`tools.py`) usada por un grafo nuevo (`tool_graph.py`) y por un servidor MCP
(`mcp_server.py`). El grafo actual (`graph.py`) no se tocó hasta terminar la comparación; después, solo las fechas (D13).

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
- **D3. Se vuelve a elegir solo si algo falló o si el modelo avisó que necesita ver el resultado,
  o si falta una fuente que declaró (D6).** Así una
  pregunta común usa dos llamadas de chat.
- **D4. El servidor MCP no tiene lógica.** Valida con el mismo modelo de pydantic y llama a la misma función.
- **D5. `hora_ns` va como texto.** Un cliente en JavaScript redondea los enteros de 19 cifras.
- **D6. Lo que el modelo declara se controla por código** (`needed_sources`). Declarar y no llamar era la causa de `both-01` y
  `both-03`. Si cumple, no cuesta nada; si no, una o dos llamadas más, hasta el máximo de rondas. No detecta una fuente que el
  modelo no declaró.
- **D7. El motivo para no consultar es una lista cerrada** (`direct_reason`), también para rechazar: el modelo llegó a usar
  "rechazar" para no buscar un costo. Si dice saludo, ayuda o tema ajeno y la pregunta nombra un equipo o un área de la base, se le
  pide revisarlo una vez. Si insiste se acepta, sin respaldo, porque hay áreas con nombres comunes ("Filtros").
  Límites: una pregunta que no nombra nada ("¿cuánto sale un rodamiento?") o que se apoya en el historial ("¿y su teléfono?")
  depende del modelo.
- **D8. Un solo "hoy" por prompt.** Antes iban la fecha real y la de referencia. Las fechas viven en la herramienta (`Tool.today`), así
  el grafo y MCP reciben las mismas. En MCP son las del momento en que el cliente lista las herramientas.
- **D9. Ante la duda, la falla se informa.** El código no puede saber si una consulta posterior reemplaza a la que falló, así que
  se lo dice a quien redacta en vez de callarlo o de afirmar que quedó sin resolver.
- **D10. Lo que ya salió bien no se ejecuta de nuevo** si el modelo repite la misma llamada en otra ronda.
- **D11. `agent_ro` sigue pudiendo leer `doc_chunks`.** Se acepta: el buscador de manuales usa ese rol, y son los mismos textos que
  el agente ya muestra. Si se cargaran documentos reservados, haría falta un rol aparte.

- **D12. `grounded` lo decide el modelo que redacta (FR-016), y a veces se equivoca.** En `n-noev-02` busca y dice que no tiene el
  costo, pero marca la respuesta con respaldo porque cuenta el estado de la orden. No inventa. Se deja como límite conocido: seguir
  ajustando el prompt por un caso ya visto sería ajustarse a la prueba. El modo actual hizo lo mismo en `m-noev-03`.
- **D13. El modo actual usa las mismas fechas calculadas (FR-017).** Antes el modelo recibía "hoy" y calculaba el mes él mismo. Ahora usa la
  misma función que las herramientas (`calendar`). Un SQL con la fecha del servidor vuelve a escribirse, con el circuito de reintentos que ya
  existía. Los textos que recibe el modo con herramientas no cambiaron, así que su medición sigue valiendo.
  Límite: "la semana pasada" o "hace tres meses" todavía los calcula el modelo; nombrar el período permite notar un error.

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
