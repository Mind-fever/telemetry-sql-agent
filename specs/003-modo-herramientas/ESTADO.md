# Estado de la etapa 1

Para seguir en otro chat. Objetivo: domingo 3/1/2027. La unión con la tesis (etapa 2) no se empieza hasta cerrar esta.

## Hecho

- **30/12/2026, pruebas** (commit `fd8fb59`): 157 pasan y ninguna se saltea, con la base local y sin Gemini ni LangSmith.
  Se corrieron con `C:\Repos\noche\agente\.venv`, porque al `.venv` de este repo le falta `mcp`. Con el propio pasan 118
  y no cargan `test_tools.py` ni `test_tools_db.py` (39 pruebas).

## Pendiente

1. Instalar `mcp==2.4.1` en el `.venv` de este repo y repetir las pruebas ahí.
2. Recorrer el diseño: herramientas, validación y decisiones.
3. Revisar los casos que fallan (ver [comparacion.md](comparacion.md)) y decidir los arreglos.
4. Escribir casos nuevos antes de tocar el código. No cambiar los que existen ni correr `eval/reservado.jsonl`.
5. Arreglar, probar y volver a comparar los dos modos. Avisar antes cuántas llamadas a Gemini se van a usar.
6. Revisor aparte al cerrar la etapa.

## Sin probar en esta etapa

- Nada con Gemini real: los 38 y 42 de 43 son de la corrida del 28/12.
- La pantalla de Streamlit a mano, en el modo con herramientas.
