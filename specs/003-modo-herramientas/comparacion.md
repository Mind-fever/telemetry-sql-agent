# Comparación de los dos modos

**El modo con herramientas acierta menos: 38 de 43, contra 42 de 43 del modo actual.** Usa menos llamadas, pero
falla en lo que más importa: combinar la base con los manuales. El modo actual sigue por defecto y no conviene cambiarlo.

Medido el 28/12/2026 de 05:48 a 07:10 con `gemini-3.5-flash-lite`, sobre los 43 casos de `eval/golden.jsonl`, sin
cambiarlos. Código: commit `2fd4152`. `eval/reservado.jsonl` no se corrió.

| | Actual | Con herramientas |
|---|---|---|
| Casos aprobados | **42/43** (97,7 %) | **38/43** (88,4 %) |
| Solo base | 15/15 | 15/15 |
| Solo manuales | 7/7 | 7/7 |
| Base y manuales | 3/3 | **1/3** |
| Rechazo de escrituras | 4/4 | 4/4 |
| Sin evidencia | 2/3 | 1/3 |
| Sin consulta | 2/2 | 2/2 |
| Casos borde | 8/8 | 7/8 |
| Seguimiento | 1/1 | 1/1 |
| Datos sin cambios al final | sí | sí |
| Llamadas de chat / de embeddings | 106 / 11 | 77 / 9 |
| Tiempo por caso, sin las pausas: mediana / p90 | 3,1 s / 5,0 s | 2,6 s / 4,8 s |

## Los casos que fallan

| Caso | Modo | Qué pasó |
|---|---|---|
| `both-01`, `both-03` | herramientas | El motivo que escribe dice que va a consultar la base **y** los manuales, pero solo pide el SQL. En `both-03` contesta la mitad y avisa que no tiene el resto. En `both-01` contesta "No tengo esa información" y no menciona la alarma que sí había encontrado. No inventa |
| `edge-05` | herramientas | "El mes pasado": el motivo dice agosto, la consulta filtra septiembre, y contesta 104 sin aclarar el mes. **Es el peor: da un número equivocado sin aviso** |
| `noev-03` | herramientas | Dice que el dato no está en la base ni en los manuales, sin haber buscado |
| `noev-01` | los dos | Dice que no tiene el precio, pero contesta directo y no lo marca como falta de evidencia |

Ningún modo cumple SC-004, que pide declarar la falta de información en todos los casos sin evidencia (2/3 y 1/3).

## Qué se propone, sin hacer todavía

1. **Que el código controle lo que el modelo declara.** Agregar a la decisión una lista de fuentes necesarias. Si nombra una
   y no la consulta, se vuelve a elegir. Es una comprobación simple y apunta a `both-01` y `both-03`.
2. **Que la respuesta nombre siempre el período** cuando la consulta filtra por fechas.
3. **No aceptar "no está" sin haber buscado**: ante una pregunta de la planta, consultar antes de contestar que falta.

No se corrigió después de medir, porque ajustar el modo para estos casos y volver a pasarlos no probaría que mejoró. Hay
que escribir casos nuevos, corregir y recién ahí volver a comparar.

## Límites

- **Una corrida por modo.** El modelo no contesta siempre igual: una diferencia de 4 casos puede cambiar. El patrón
  de `both` se repite en 2 de 3 casos, pero son solo 3.
- **La corrida se hizo en partes.** Gemini respondió 39 veces "503, mucha demanda". La evaluación corta ahí y después
  se corrieron los casos que faltaban. De cada caso vale el primer resultado completo; ninguno se repitió por haber fallado.
  Las partes están en `comparacion/partes/`.
- **Los tiempos son aproximados.** Había una pausa de 4,5 s antes de cada llamada para respetar el límite por minuto y se
  restó. Los tiempos de los archivos la incluyen, así que ahí SC-006 no sirve. El servicio estaba saturado.
- Las llamadas de la tabla son las de los intentos que valen. En total hubo 263 pedidos, con la carga de los manuales y
  los que fallaron.
- LangSmith estuvo apagado, así que no hay trazas.
- No se comparó con la telemetría conectada: el modo actual no la tiene.

Detalle por caso: [actual](comparacion/actual.md) y [herramientas](comparacion/herramientas.md).
