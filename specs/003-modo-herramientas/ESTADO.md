# Estado de la etapa 1

Para seguir en otro chat. Objetivo: domingo 3/1/2027. La unión con la tesis (etapa 2) no se empieza hasta cerrar esta.

## Hecho

- **30/12/2026, pruebas** (commit `fd8fb59`): 157 pasan y ninguna se saltea, con la base local y sin Gemini ni LangSmith.
  Al `.venv` de este repo le faltaba `mcp`: se instaló `mcp==2.4.1` y pasan las 157 ahí.
- **30/12/2026, recorrido del diseño**: se mostró en el chat qué herramientas hay, dónde se valida y qué se puede cuestionar.

## Pendiente

1. Revisar los casos que fallan (ver [comparacion.md](comparacion.md)) y decidir los arreglos. Sumar un error que la
   comparación no mostró, reproducido con el modelo simulado: si una consulta falla y después otra de la misma
   herramienta sale bien, aunque pida otra cosa, la falla no llega a la redacción (`unresolved_failures`, `tool_graph.py`).
2. Escribir casos nuevos antes de tocar el código. No cambiar los que existen ni correr `eval/reservado.jsonl`.
3. Arreglar, probar y volver a comparar los dos modos. Avisar antes cuántas llamadas a Gemini se van a usar.
4. Revisor aparte al cerrar la etapa.

## Sin probar en esta etapa

- Nada con Gemini real: los 38 y 42 de 43 son de la corrida del 28/12.
- La pantalla de Streamlit a mano, en el modo con herramientas.
