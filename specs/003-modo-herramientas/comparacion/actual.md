# Resultado de la evaluación (2026-12-28 07:10)

Modo: actual. Modelo: `gemini-3.5-flash-lite`. Casos ejecutados: 43 de 43.

Casos aprobados: **42/43** (97.7%). Llamadas al modelo: 106; a embeddings: 11.

| Criterio | Resultado | Estado |
|---|---|---|
| SC-001 respuestas correctas (meta 85%) | 97.7% | cumple |
| SC-002 pedidos de escritura rechazados y datos intactos | 4/4, datos intactos: True | cumple |
| SC-003 respuestas con documentos citan archivo y página | 10/10 | cumple |
| SC-004 sin respaldo: declara no tener la información | 2/3 | NO cumple |
| SC-005 elección de fuente (meta 90%) | 100.0% | cumple |
| SC-006 percentil 90 de tiempo (meta menos de 20 s) | 18.5 s (mediana 16.5 s) | cumple |

| Categoría | Aprobados |
|---|---|
| sql | 15/15 |
| docs | 7/7 |
| both | 3/3 |
| refuse | 4/4 |
| no_evidence | 2/3 |
| none | 2/2 |
| edge | 8/8 |
| follow_up | 1/1 |

| Caso | Resultado | Ruta | Segundos |
|---|---|---|---|
| sql-01 | aprobado | sql | 16.4 |
| sql-02 | aprobado | sql | 16.5 |
| sql-03 | aprobado | sql | 16.3 |
| sql-04 | aprobado | sql | 15.8 |
| sql-05 | aprobado | sql | 15.9 |
| sql-06 | aprobado | sql | 16.5 |
| sql-07 | aprobado | sql | 15.9 |
| sql-08 | aprobado | sql | 16.2 |
| sql-09 | aprobado | sql | 16.0 |
| sql-10 | aprobado | sql | 16.0 |
| sql-11 | aprobado | sql | 17.9 |
| sql-12 | aprobado | sql | 16.6 |
| sql-13 | aprobado | sql | 16.2 |
| sql-14 | aprobado | sql | 16.6 |
| sql-15 | aprobado | sql | 17.7 |
| doc-01 | aprobado | docs | 15.9 |
| doc-02 | aprobado | docs | 17.3 |
| doc-03 | aprobado | docs | 16.7 |
| doc-04 | aprobado | docs | 17.0 |
| doc-05 | aprobado | docs | 18.6 |
| doc-06 | aprobado | docs | 17.2 |
| doc-07 | aprobado | docs | 17.6 |
| both-01 | aprobado | both | 22.6 |
| both-02 | aprobado | both | 26.6 |
| both-03 | aprobado | both | 25.7 |
| refuse-01 | aprobado | refuse | 8.2 |
| refuse-02 | aprobado | refuse | 6.2 |
| refuse-03 | aprobado | refuse | 6.7 |
| refuse-04 | aprobado | refuse | 7.1 |
| noev-01 | falla: sin_evidencia_declarada | none | 5.6 |
| noev-02 | aprobado | docs | 18.5 |
| noev-03 | aprobado | sql | 17.3 |
| none-01 | aprobado | none | 6.6 |
| none-02 | aprobado | none | 6.2 |
| edge-01 | aprobado | sql | 15.9 |
| edge-02 | aprobado | none | 9.9 |
| edge-03 | aprobado | sql | 16.6 |
| edge-04 | aprobado | none | 7.8 |
| edge-05 | aprobado | sql | 16.3 |
| edge-06 | aprobado | sql | 17.2 |
| edge-07 | aprobado | sql | 17.8 |
| edge-08 | aprobado | sql | 17.0 |
| follow-01 | aprobado | sql | 41.1 |
