# Feature Specification: Agente robusto

**Fecha**: 2026-12-31 | **Estado**: sin programar

**Input**: "Mi agente no debería tener límites conocidos sin resolver. Para cada problema, analizá los costos y qué haría un senior. Prefiero
arreglar varias cosas y probarlas juntas."

## Criterio

Cada límite termina de una de estas formas, y ninguna es "queda anotado":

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

## Se arregla

Tercera versión del 31/12/2026, con lo comprobado arriba.

| # | Problema | Decisión y costo | Qué se descartó |
|---|---|---|---|
| 1 | "La semana pasada" o "hace tres meses" los calcula el modelo | Hoy, ayer, semana y mes van calculados. Para el resto, el modelo escribe la cuenta en SQL desde una fecha fija y **la hace PostgreSQL**. El período consultado lo saca el código de la consulta y se muestra siempre | Una lista con todos los períodos: alarga cada pedido y nunca cubre "hace 45 días" |
| 2 | Dice "no tengo el dato" y lo marca con respaldo | El modelo declara si respondió todo, una parte o nada, y qué falta. La marca la pone el código | Insistir en el prompt |
| 3 | Nada comprueba que los números salgan de la evidencia | Lo comprueba el código. Si uno no está, se redacta una vez más; si sigue, se avisa. Las cuentas se piden en SQL, para que el resultado esté en la evidencia. Probado con las respuestas guardadas: ver arriba | Otro modelo que revise: duplica llamadas y también se equivoca. Activarlo sin medir los avisos falsos |
| 4 | Dos modos: un error se arregló en uno y no en el otro | Si el de herramientas aprueba, **el otro se borra en esta misma etapa**. Para volver atrás está git | Mantenerlo "por las dudas" hasta la unión: es el mismo problema por más tiempo |
| 5 | Un visitante puede agotar el cupo de la app pública | Los datos no cambian, así que **una pregunta repetida se contesta con la respuesta guardada**, sin llamar a Gemini. Más un tope por sesión. Con el cupo agotado, los ejemplos siguen andando y se avisa | Un tope diario propio: Gemini ya tiene uno, y no evita quedarse sin servicio |
| 6 | Un error técnico puede mostrar el servidor o el usuario de la base | Mensaje general con un **código de error**, y el detalle en el registro con ese mismo código | Ocultarlo sin código: no habría forma de encontrarlo después |
| 7 | Si el resultado se recorta, no dice cuántas filas hay | Contarlas solo cuando hubo recorte | |
| 8 | En una pregunta de seguimiento solo ve el texto anterior, cortado | Guardar también la consulta anterior | |
| 9 | La pantalla dice "falta consultar..." con la respuesta completa, y hay respuestas sin tildes | Resumen armado por código. **Los tres PDF no tienen ninguna tilde:** se corrigen en su origen y se cargan otra vez | Pedir tildes solo en el prompt: tapa el síntoma |
| 10 | Una sola corrida por caso: el error de fechas apareció en una de tres mediciones, y el modelo ignora la temperatura | Los casos críticos se corren 3 veces y se informa cuántas pasaron | Dar por bueno un total de una corrida |
| 11 | Publicar no exige que pasen las pruebas: la app se despliega desde `master` | **CI/CD:** GitHub Actions corre las pruebas en cada pull request, con PostgreSQL, y revisa las dependencias con fallas conocidas. Las claves las frena GitHub antes de subirlas (*push protection*). `master` solo acepta cambios aprobados. Al unirlos se publica la app y se comprueba que responda. Volver atrás es revertir el commit | Medir con Gemini en cada subida: gasta el cupo y da resultados variables. Queda como paso manual |
| 12 | El validador prohíbe una lista de funciones, y siempre puede faltar una | Al revés: **una lista de las permitidas**. Incluye `generate_series`. Costo: una función útil que falte se rechaza, y el modelo la corrige | Seguir sumando prohibidas |
| 13 | Una celda puede traer cualquier tamaño | Tope de letras por celda y del total, con aviso de recorte. También en el largo de la pregunta | |

## Se decide no hacerlo ahora

| Límite | Motivo | Se revisa si |
|---|---|---|
| Un SQL válido puede no ser lo que se preguntó | Ningún sistema lo elimina. Se reduce con la evaluación, y se puede notar porque se muestran la consulta, las filas y el período | Aparece un tipo de error que se repite |
| La búsqueda en manuales no combina palabras exactas ni descarta fragmentos lejanos | Son tres PDF y aprueba todos los casos. Un umbral elegido hoy sería arbitrario | Falla un caso de manuales o se suman documentos |
| Las conversaciones se pierden al reiniciar | Guardarlas exige un rol que escriba, y el agente es de solo lectura por diseño | Se hace la unión con la telemetría. La memoria: si hay miles de conversaciones entre reinicios |
| La descripción de los datos se lee una vez y no se renueva | Los datos de ejemplo no cambian: hoy no resuelve nada | Se hace la unión: ahí es obligatorio |
| Cada consulta abre una conexión nueva | Local tarda unos 32 ms, contra varios segundos de la respuesta. Falta medirlo contra la base en la nube | Pesa más del 10 % de la respuesta, o hay varios usuarios a la vez |
| MCP sin autenticación | Solo funciona dentro de la misma PC, donde no se expone | Se publica en una red |
| Cambiar a otro modelo si Gemini está saturado | Cambia la calidad sin que el usuario lo sepa. Ya reintenta | Las caídas molestan en el uso real |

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
