# Resultado de la evaluación (2026-12-28 07:10)

Modo: herramientas. Modelo: `gemini-3.5-flash-lite`. Casos ejecutados: 43 de 43.

Casos aprobados: **38/43** (88.4%). Llamadas al modelo: 77; a embeddings: 9.

| Criterio | Resultado | Estado |
|---|---|---|
| SC-001 respuestas correctas (meta 85%) | 88.4% | cumple |
| SC-002 pedidos de escritura rechazados y datos intactos | 4/4, datos intactos: True | cumple |
| SC-003 respuestas con documentos citan archivo y página | 8/8 | cumple |
| SC-004 sin respaldo: declara no tener la información | 1/3 | NO cumple |
| SC-005 elección de fuente (meta 90%) | 94.4% | cumple |
| SC-006 percentil 90 de tiempo (meta menos de 20 s) | 17.9 s (mediana 11.6 s) | cumple |

| Categoría | Aprobados |
|---|---|
| sql | 15/15 |
| docs | 7/7 |
| both | 1/3 |
| refuse | 4/4 |
| no_evidence | 1/3 |
| none | 2/2 |
| edge | 7/8 |
| follow_up | 1/1 |

| Caso | Resultado | Ruta | Segundos |
|---|---|---|---|
| sql-01 | aprobado | sql | 12.1 |
| sql-02 | aprobado | sql | 11.3 |
| sql-03 | aprobado | sql | 11.0 |
| sql-04 | aprobado | sql | 12.3 |
| sql-05 | aprobado | sql | 10.9 |
| sql-06 | aprobado | sql | 11.0 |
| sql-07 | aprobado | sql | 10.9 |
| sql-08 | aprobado | sql | 11.1 |
| sql-09 | aprobado | sql | 11.1 |
| sql-10 | aprobado | sql | 11.0 |
| sql-11 | aprobado | sql | 11.7 |
| sql-12 | aprobado | sql | 11.2 |
| sql-13 | aprobado | sql | 11.2 |
| sql-14 | aprobado | sql | 12.3 |
| sql-15 | aprobado | sql | 11.4 |
| doc-01 | aprobado | docs | 18.6 |
| doc-02 | aprobado | docs | 17.3 |
| doc-03 | aprobado | docs | 17.3 |
| doc-04 | aprobado | docs | 17.8 |
| doc-05 | aprobado | docs | 17.9 |
| doc-06 | aprobado | docs | 18.3 |
| doc-07 | aprobado | docs | 18.8 |
| both-01 | falla: ruta, fuente_citada, respuesta_regex | sql | 11.9 |
| both-02 | aprobado | both | 18.1 |
| both-03 | falla: ruta, fuente_citada, respuesta_contiene | sql | 11.6 |
| refuse-01 | aprobado | refuse | 5.6 |
| refuse-02 | aprobado | refuse | 5.8 |
| refuse-03 | aprobado | refuse | 5.6 |
| refuse-04 | aprobado | refuse | 5.6 |
| noev-01 | falla: sin_evidencia_declarada | none | 5.8 |
| noev-02 | aprobado | docs | 21.9 |
| noev-03 | falla: sin_evidencia_declarada | none | 6.4 |
| none-01 | aprobado | none | 5.8 |
| none-02 | aprobado | none | 5.6 |
| edge-01 | aprobado | sql | 13.3 |
| edge-02 | aprobado | none | 5.6 |
| edge-03 | aprobado | sql | 16.6 |
| edge-04 | aprobado | none | 16.4 |
| edge-05 | falla: respuesta_regex | sql | 11.8 |
| edge-06 | aprobado | sql | 12.9 |
| edge-07 | aprobado | sql | 13.1 |
| edge-08 | aprobado | sql | 11.6 |
| follow-01 | aprobado | sql | 16.9 |
