# Tareas

Los commits los hace el autor. Todo se programa y se prueba con el modelo simulado, y se mide una sola vez con Gemini.

- [x] T001 Revisión del código y decisión de cada límite.
- [x] T002 Casos nuevos, antes del código: períodos, dato faltante, números y seguimiento.
- [x] T003 Probar el control de números con las respuestas guardadas: 0 avisos falsos de 110, 60 de 64 detectados. Se hace (3).
- [x] T004 Períodos (1), marca de respaldo (2) y control de números (3).
- [x] T005 Errores con código (6), total de filas (7), seguimiento (8), funciones permitidas (12) y tamaños (13).
- [x] T006 Respuestas guardadas y tope por sesión (5), textos de la pantalla (9).
- [x] T007a Tildes en los PDF: mismo texto y mismas páginas.
- [x] T007b Cargarlos en la base local y rehacer `db/dump/`, que todavía tiene el texto sin tildes. Usa embeddings: avisar antes.
- [x] T008a CI escrita y probada en esta PC: copia limpia, base nueva, 212 pruebas. En GitHub pasa desde el commit `e3781e7`.
- [x] T008b A cargo del autor: `master` protegida. *Push protection* la prende el autor en GitHub y no se pudo comprobar desde acá.
- [x] T008c repeticiones en la evaluación (10).
- [x] T009 Todas las pruebas y revisión independiente: 11 hallazgos y 2 detalles corregidos. Los que quedaron por decisión son P-31 y P-32.
- [x] T009b Casos nuevos (24 y 24 sellados), criterios para aprobar y avisos de números en el informe. Sin llamadas a Gemini.
- [x] T010a Primera tanda: sin fallas graves, no cumple el criterio 3. Corregido (P-38).
- [x] T010c Segunda tanda: 26 de 27, con una falla grave. No cumple.
- [x] T010d P-39 corregido para la base y mejorado para los manuales. Preguntas nuevas sin usar: `nuevos_004g.jsonl`.
- [ ] T010e Medir `nuevos_004g` 3 veces (unas 75 llamadas). Si falla, no seguir con el resto: ver la spec.
- [ ] T010 Medición con Gemini: avisar antes cuántas llamadas. Casos, orden y criterios en la spec, "Cómo se mide y qué alcanza".
- [ ] T010b Guardar las respuestas de los ejemplos con `scripts/build_examples.py`, con el código ya definitivo.
- [ ] T011 Si aprueba: herramientas como único modo y se borra el otro (4). README y resultados.
- [ ] T011b Con el código final y el visto bueno del autor: `sellado_004.jsonl` y `reservado.jsonl`, una sola vez.
- [ ] T012 A cargo del autor, antes de unir a `master`: cargar los manuales en Neon y comprobar los ejemplos (P-36). Pasos en `docs/guia-tecnica.md`, "Publicar una versión nueva".

Orden para medir: T007b, T010, T011, T011b, T010b y T012. Los ejemplos van después de T011 porque borrar el modo viejo cambia la huella del código.
