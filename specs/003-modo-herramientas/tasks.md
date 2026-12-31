# Tasks: Modo con herramientas y servidor MCP

## Parte A. Lo que necesita el recorrido mínimo

- [x] T001 `DB_PORT` en `docker-compose.yml`, para no chocar con otra base de la estación.
- [x] T002 `tools.py`: registro, manuales y telemetría.
- [x] T003 `tool_graph.py`: elegir, ejecutar y sintetizar, con el registro de decisiones.
- [x] T004 `mcp_server.py`.
- [x] T005 `EMBEDDINGS_FALSOS` y `GEMINI_MAX_ATTEMPTS`, para pruebas sin cuota y para no reintentar.
- [x] T006 `tests/test_tools.py`.
- [x] T007 Revisión y correcciones de la parte A.

## Parte B. Agente mejorado

- [x] T008 Herramienta `consultar_sql` sobre el validador existente (FR-005, FR-008, FR-009).
- [x] T009 Selección del modo por configuración, en la CLI y en la interfaz (FR-001).
- [x] T010 `run_eval.py --mode`, contando llamadas al modelo (historia 4).
- [x] T011 Pruebas de T008 a T010 y prueba de MCP contra la base.
- [x] T012 Comparación de los dos modos.
- [x] T013 README, `.env.example` y contrato de la respuesta.
- [x] T014 Revisión y correcciones de la parte B.

## Parte C. Arreglos después de la primera comparación (30/12/2026)

- [x] T015 Casos nuevos antes del código: `eval/nuevos_003.jsonl` y `eval/nuevos_003b.jsonl`. `golden.jsonl` no cambió.
- [x] T016 `eval/comparar.py`: pausas, tope de pedidos, reanudación y huella del código.
- [x] T017 Medición previa a los arreglos.
- [x] T018 Fuentes declaradas y controladas (FR-011).
- [x] T019 Motivo cerrado para no consultar o rechazar (FR-012).
- [x] T020 Un solo "hoy", también por MCP, y sin el reloj del servidor (FR-013).
- [x] T021 La respuesta nombra el período (FR-014).
- [x] T022 Fallas sin ocultar ni inventar (FR-015).
- [x] T023 Falta de datos marcada, también en respuestas parciales (FR-016).
- [x] T024 Revisión independiente y correcciones.
- [x] T025 Comparación completa de los dos modos con el código final: 65 de 66 cada uno.
- [x] T026 Casos de fechas que comparan el número, antes del código: `eval/nuevos_003c.jsonl`. `edge-05` aprueba cualquier respuesta que diga "septiembre".
- [x] T027 Fechas calculadas, período nombrado y sin el reloj del servidor en el modo actual (FR-017), con pruebas.
- [x] T028 Volver a medir el modo actual: 59 de 60, con las fechas bien. Quedaron 6 casos sin medir (`comparacion-3/`).
