# Tareas

Los commits los hace el autor. Todo se programa y se prueba con el modelo simulado, y se mide una sola vez con Gemini.

- [x] T001 Revisión del código y decisión de cada límite.
- [x] T002 Casos nuevos, antes del código: períodos, dato faltante, números y seguimiento.
- [x] T003 Probar el control de números con las respuestas guardadas: 0 avisos falsos de 110, 60 de 64 detectados. Se hace (3).
- [x] T004 Períodos (1), marca de respaldo (2) y control de números (3).
- [x] T005 Errores con código (6), total de filas (7), seguimiento (8), funciones permitidas (12) y tamaños (13).
- [x] T006 Respuestas guardadas y tope por sesión (5), textos de la pantalla (9).
- [x] T007a Tildes en los PDF: mismo texto y mismas páginas.
- [ ] T007b Cargarlos en la base local y rehacer `db/dump/`, que todavía tiene el texto sin tildes. Usa embeddings: avisar antes.
- [x] T008a CI escrita y probada en esta PC: copia limpia, base nueva, 212 pruebas. Falta verla correr en GitHub.
- [ ] T008b A cargo del autor: proteger `master` y prender *push protection*.
- [x] T008c repeticiones en la evaluación (10).
- [x] T009 Todas las pruebas y revisión independiente: 11 hallazgos y 2 detalles corregidos. Los que quedaron por decisión son P-31 y P-32.
- [ ] T010 Medición del lote con Gemini: avisar antes cuántas llamadas. Casos: los de siempre una vez y `nuevos_004.jsonl` 3 veces.
- [ ] T010b Guardar las respuestas de los ejemplos con `scripts/build_examples.py`, con el código ya definitivo.
- [ ] T011 Si aprueba: herramientas como único modo y se borra el otro (4). README y resultados.
