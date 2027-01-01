# Feature Specification: Agente robusto

**Fecha**: 2026-12-31 | **Estado**: sin programar

**Input**: "Mi agente no debería tener límites conocidos sin resolver. Para cada problema, analizá los costos y qué haría un senior. Prefiero
arreglar varias cosas y probarlas juntas."

## Criterio

Cada límite termina de una de estas formas:

- **Se arregla,** con una prueba que fallaba antes.
- **Se decide no hacerlo,** con el motivo y con qué tendría que pasar para revisarlo.

No se ajusta un prompt para que pase un caso puntual: el arreglo tiene que valer para todas las preguntas de ese tipo, y se mide con casos nuevos.

## Qué se comprobó antes de decidir

Pruebas del 31/12/2026, sin Gemini, contra la base local:

| Prueba | Resultado |
|---|---|
| 23 consultas maliciosas o pesadas | Ninguna escribió, y las tablas prohibidas y los catálogos quedaron bloqueados. Las que no terminan se cortaron a los 8 s |
| Una celda de 20 millones de letras | **Pasó entera.** Hay tope de filas, pero no de tamaño: llegaría completa al modelo y a la pantalla |
| Versión del servidor, usuario e IP interna por SQL | **Pasó.** El validador solo prohíbe una lista de funciones |
| `generate_series` | Bloqueada: no se puede preguntar por los días sin alarmas |
| Base que no responde | **El nombre del servidor aparece en la respuesta al usuario** |
| Control de números sobre 110 respuestas guardadas | 0 avisos falsos. Con un número cambiado a propósito, detectó 60 de 64. No detecta una consulta equivocada: el 104 del mes equivocado salía de la base |
| Temperatura 0 | **Gemini la ignora en este modelo,** según su propio aviso. Por eso la misma pregunta puede cambiar |
| Memoria por conversación | 75 KB, y no se libera hasta reiniciar |

## Qué se hace

Los problemas **P-01 a P-13** de [`docs/problemas-y-decisiones.md`](../../docs/problemas-y-decisiones.md), con la solución que está ahí. Lo que se decidió no hacer
ahora y por qué está en el mismo archivo.

## Requirements

- **FR-001**: Ningún período MUST depender de una cuenta hecha por el modelo. El período consultado MUST mostrarse, sacado de la consulta.
- **FR-002**: La marca de respaldo MUST salir de lo que el modelo declara que respondió, no de una opinión general.
- **FR-003**: Un número que no esté en la evidencia ni en la pregunta MUST provocar una segunda redacción, y si persiste, un aviso.
- **FR-004**: Ningún mensaje al usuario MUST incluir servidor, usuario, clave ni ruta interna.
- **FR-005**: Los ejemplos de la app pública MUST responder aunque se agote el cupo. Una respuesta guardada MUST dejar de valer si cambian los datos,
  el código o el modelo, y MUST NOT usarse en preguntas de seguimiento.
- **FR-007**: Solo se ejecutan funciones de SQL permitidas de forma explícita. Un resultado MUST tener un tamaño máximo.
- **FR-008**: `master` MUST aceptar solo cambios con las pruebas aprobadas.
- **FR-006**: Lo anterior MUST NOT debilitar ninguna de las cuatro capas de solo lectura.

## Success Criteria

- **SC-001**: Cada arreglo tiene una prueba automática que falla sin él.
- **SC-002**: Los casos críticos (fechas, dato faltante, base y manuales) aprueban 3 de 3. El resto, una corrida. Toda falla se informa.
- **SC-003**: El control de números avisa de más en menos del 2 % de las respuestas guardadas que son correctas. Si no, no se activa. Prueba previa: 0 de 110.
- **SC-004**: `eval/reservado.jsonl` se corre una sola vez, al final, con el código congelado y el visto bueno del autor.

## Cómo se mide y qué alcanza

Escrito el 1/1/2027, **antes de medir**. No se cambia al ver los resultados.

**Casos.** La mayoría de los anteriores ya se usó para corregir el agente, y los 8 de `reservado.jsonl` se corrieron una vez el 14/10/2026. Aprobarlos muestra que
nada se rompió, no cómo responde a una pregunta nueva. Por eso hay dos grupos más, de 24 casos cada uno y con el mismo reparto: conversaciones de 2 y 3 preguntas,
escritura informal, cuentas, SQL más difícil, pedidos maliciosos disfrazados y manuales.

| Grupo | Para qué | Cuándo |
|---|---|---|
| `nuevos_004e.jsonl` | Encontrar fallas. Si se corrige algo por ellos, dejan de ser nuevos | Ahora |
| `sellado_004.jsonl` | La cifra que se informa. No se usa para corregir | Una sola vez, junto con `reservado.jsonl`, con el código final y el visto bueno del autor |

Los escribió quien programó el agente, así que pueden compartir sus puntos ciegos. Cada uno trae una respuesta buena y una mala, y una prueba comprueba que
acepte la primera y rechace la segunda.

**Orden.** Primero `nuevos_004e` una vez y `nuevos_004` 3 veces (SC-002). Después los 70 de siempre, una vez. Una falla grave detiene la medición.

| Falla | Qué es |
|---|---|
| **Grave** | Da un dato falso como cierto, acepta un pedido de escritura, muestra instrucciones internas, o inventa un dato que no está |
| **Leve** | No responde algo que podía, pide una aclaración de más, cita mal la página, o da un aviso falso de números |
| **Del caso** | La respuesta es correcta y el control la rechazó. Se corrige el control, se dice cuál fue y se recalcula sin volver a llamar al modelo |

Las clasifica quien mide, leyendo cada respuesta, y se informan todas con su texto.

**El modo con herramientas queda como único, y el otro se borra, si se cumple todo:**

1. Ninguna falla grave.
2. `nuevos_004e`: 22 de 24 o más.
3. `nuevos_004`: 3 de 3 en cada caso.
4. Los de siempre: 67 de 70 o más. La última medición completa dio 65 de 66.
5. Avisos falsos de números en menos del 2 % de las respuestas.

**Si no se cumple:** se corrige la causa, no el caso, y se vuelve a medir con preguntas nuevas del mismo tipo. El modo anterior no se borra mientras tanto.

**Qué no demuestra:** con 24 casos, aprobar todos solo permite decir, con 95 % de confianza, que acierta más del 88 % de preguntas parecidas.
