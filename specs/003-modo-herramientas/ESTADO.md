# Estado de la etapa 1

Para seguir en otro chat. Actualizado el 31/12/2026. La unión con la tesis no se empieza hasta cerrar esta etapa.

## Hecho

- `mcp==2.4.1` instalado en el `.venv`.
- Arreglos del modo con herramientas (FR-011 a FR-016, decisiones D6 a D11 y tareas T015 a T024). El modo actual (`graph.py`) cambió solo en las fechas, después de la comparación (FR-017).
- 212 pruebas pasan, sin Gemini. La prueba de punta a punta con el middleware pasa 19 de 19, con modelo simulado; está en la copia
  `C:\Repos\noche\tesis` y necesitó una línea nueva en `test_recorrido.py`, sin commitear.
- Revisión independiente hecha. Lo que no se arregló quedó como límite en `plan.md` (D7).

## Mediciones con Gemini (`comparacion-2/`)

| Archivo | Qué es |
|---|---|
| `antes.jsonl` | Casos nuevos, modo con herramientas sin arreglos |
| `despues.jsonl` | 59 casos, los dos modos, con los arreglos **anteriores a la revisión** |
| `antes_b.jsonl` | 7 casos distintos, los dos modos, también antes de la revisión |
| `final.jsonl` | **La que vale.** Código final (huella `c029f13815`), los dos modos, 66 casos cada uno: 65 y 65 (T025) |

En `golden.jsonl`, con `final.jsonl`: herramientas 43 de 43 y actual 42 de 43. El 28/12 eran 38 y 42. Es una corrida por modo: una
diferencia de un caso no dice cuál es mejor. El detalle está en `comparacion.md`.
Después de medir se corrigieron controles de los casos nuevos y se recalculó lo guardado, sin llamar al modelo.

- Fechas del modo actual corregidas y medidas (`comparacion-3/`): 59 de 60.
- T025, la comparación completa: 65 de 66 en cada modo. `comparacion.md` y los README están al día.
- Pantalla de Streamlit abierta en el modo con herramientas (31/12): una pregunta que combina base y manuales y un pedido de borrado, que rechazó.

## Pendiente

Lo que sigue es `specs/004-agente-robusto/`. Incluye estos dos detalles de la pantalla:

- En la pantalla, el texto debajo de "Fuente" es el motivo de la última decisión y puede decir "falta consultar..." cuando la respuesta ya está completa.
- Algunas respuestas copian los manuales sin tildes.

`eval/reservado.jsonl` no se corrió. LangSmith estuvo encendido en las mediciones del 30/12, como dice el `.env`, y apagado en las del 31/12.

## Orden decidido el 30/12/2026

Cerrar el agente (T025 y README), después la tesis sola: capacidad máxima y latencia. La unión va al final.
La tesis se trabaja en un chat aparte, en su propio repo. En este chat queda solo el cierre del agente.

## Para la unión con la tesis (sin decidir)

Prioridad del autor: que sea escalable y defendible como trabajo de ingeniería, con SDD. Propuesta: especificación nueva (005). La 004 es `specs/004-agente-robusto/`.

- Registro de equipos: el agente usa `P-101` y la telemetría `equipo-10`.
- Contrato de `telemetria.mediciones`, probado desde los dos repos.
- Conexiones: hoy cada consulta abre una (`db.py`). Medir y, si hace falta, usar un pool.
- Conversaciones: hoy viven en memoria (`MemorySaver`). Se pierden al reiniciar y no se comparten entre procesos.
- MCP: hoy habla por entrada y salida estándar, sin autenticación. Publicarlo en red la exige.
