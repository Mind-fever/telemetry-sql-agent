# Estado de la etapa 1

Para seguir en otro chat. Actualizado el 30/12/2026. La unión con la tesis no se empieza hasta cerrar esta etapa.

## Hecho

- `mcp==2.4.1` instalado en el `.venv`.
- Arreglos del modo con herramientas (FR-011 a FR-016, decisiones D6 a D11 y tareas T015 a T024). El modo actual (`graph.py`) no cambió.
- 210 pruebas pasan, sin Gemini. La prueba de punta a punta con el middleware pasa 19 de 19, con modelo simulado; está en la copia
  `C:\Repos\noche\tesis` y necesitó una línea nueva en `test_recorrido.py`, sin commitear.
- Revisión independiente hecha. Lo que no se arregló quedó como límite en `plan.md` (D7).

## Mediciones con Gemini (`comparacion-2/`)

| Archivo | Qué es |
|---|---|
| `antes.jsonl` | Casos nuevos, modo con herramientas sin arreglos |
| `despues.jsonl` | 59 casos, los dos modos, con los arreglos **anteriores a la revisión** |
| `antes_b.jsonl` | 7 casos distintos, los dos modos, también antes de la revisión |
| `final.jsonl` | Código final. En curso: primero los 32 casos que tocan los últimos arreglos |

En `golden.jsonl`, con `despues.jsonl`: herramientas 43 de 43 y actual 42 de 43. El 28/12 eran 38 y 42. Es una corrida por modo: una
diferencia de un caso no dice cuál es mejor.
Después de medir se corrigieron controles de los casos nuevos y se recalculó lo guardado, sin llamar al modelo.

## Pendiente

1. T025: comparación completa con el código final. Unas 285 llamadas para los dos modos; el límite es de 500 por día. El mismo comando
   sigue por los casos que falten:
   `python eval/comparar.py correr --out specs/003-modo-herramientas/comparacion-2/final.jsonl --cases eval/nuevos_003b.jsonl eval/nuevos_003.jsonl eval/golden.jsonl --max-calls 340`
2. Con ese resultado, actualizar `comparacion.md` y los números del README.
3. Abrir a mano la pantalla de Streamlit en el modo con herramientas.

`eval/reservado.jsonl` no se corrió. LangSmith estuvo encendido en las mediciones, como dice el `.env`.

## Para la unión con la tesis (sin decidir)

Prioridad del autor: que sea escalable y defendible como trabajo de ingeniería, con SDD. Propuesta: especificación nueva (004).

- Registro de equipos: el agente usa `P-101` y la telemetría `equipo-10`.
- Contrato de `telemetria.mediciones`, probado desde los dos repos.
- Conexiones: hoy cada consulta abre una (`db.py`). Medir y, si hace falta, usar un pool.
- Conversaciones: hoy viven en memoria (`MemorySaver`). Se pierden al reiniciar y no se comparten entre procesos.
- MCP: hoy habla por entrada y salida estándar, sin autenticación. Publicarlo en red la exige.
