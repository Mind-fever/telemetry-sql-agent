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

- [ ] T008 Herramienta `consultar_sql` sobre el validador existente (FR-005, FR-008, FR-009).
- [ ] T009 Selección del modo por configuración, en la CLI y en la interfaz (FR-001).
- [ ] T010 `run_eval.py --mode`, contando llamadas al modelo (historia 4).
- [ ] T011 Pruebas de T008 a T010 y prueba de MCP contra la base.
- [ ] T012 Comparación de los dos modos.
- [ ] T013 README, `.env.example` y contrato de la respuesta.
- [ ] T014 Revisión y correcciones de la parte B.
