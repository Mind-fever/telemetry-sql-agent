# Problemas y decisiones

El registro único de los problemas del agente: qué se encontró, cómo se resuelve, qué cuesta y qué se descartó. Las specs toman de acá lo que
van a programar y no repiten el análisis.

**Cómo se usa**

- Un problema se anota apenas aparece, aunque no tenga solución. El número no se reutiliza.
- **Estados:** *a resolver*, *resuelto* (con la prueba que lo demuestra) o *no por ahora* (con el motivo y qué haría revisarlo).
- La evidencia va primero: si no se comprobó, dice "sin comprobar".
- Al resolver uno, se mueve de tabla en el mismo cambio que trae el código.

Actualizado: 1/1/2027.

## A resolver

Se programan en `specs/004-agente-robusto/`. La evidencia está en esa spec.

**P-01, P-02, P-03, P-05, P-08, P-09 y P-10 ya están programados y probados con el modelo simulado.** Pasan a "Resuelto" si aprueban la medición con Gemini.
P-04 depende de esa medición. En P-11 falta ver correr la CI en GitHub y proteger `master`.

| N.º | Problema | Solución y costo | Qué se descartó |
|---|---|---|---|
| P-01 | "La semana pasada" o "hace tres meses" los calcula el modelo | Hoy, ayer, semana y mes van calculados. Para el resto, el modelo escribe la cuenta en SQL desde una fecha fija y **la hace PostgreSQL**. El período consultado lo saca el código de la consulta y se muestra siempre | Una lista con todos los períodos: alarga cada pedido y nunca cubre "hace 45 días" |
| P-02 | Dice "no tengo el dato" y lo marca con respaldo | El modelo declara si respondió todo, una parte o nada, y qué falta. La marca la pone el código | Insistir en el prompt |
| P-03 | Nada comprueba que los números salgan de la evidencia | Lo comprueba el código. Si uno no está, se redacta una vez más; si sigue, se avisa. Las cuentas se piden en SQL, para que el resultado esté en la evidencia. Con las respuestas guardadas: 0 avisos falsos en las que controla y detectó 130 de 149 números cambiados. Se le escapan los que coinciden con otro número de la evidencia | Otro modelo que revise: duplica llamadas y también se equivoca. Activarlo sin medir los avisos falsos |
| P-04 | Dos modos: un error se arregló en uno y no en el otro | Si el de herramientas aprueba, **el otro se borra en esta misma etapa**. Para volver atrás está git | Mantenerlo "por las dudas" hasta la unión: es el mismo problema por más tiempo |
| P-05 | Un visitante puede agotar el cupo de la app pública | Los datos no cambian, así que **una pregunta repetida se contesta con la respuesta guardada**, sin llamar a Gemini. Más un tope por sesión. Con el cupo agotado, los ejemplos siguen andando y se avisa | Un tope diario propio: Gemini ya tiene uno, y no evita quedarse sin servicio |
| P-08 | En una pregunta de seguimiento solo ve el texto anterior, cortado | Guardar también la consulta anterior | — |
| P-09 | La pantalla dice "falta consultar..." con la respuesta completa, y hay respuestas sin tildes | Resumen armado por código. **Los tres PDF no tienen ninguna tilde:** se corrigen en su origen y se cargan otra vez | Pedir tildes solo en el prompt: tapa el síntoma |
| P-10 | Una sola corrida por caso: el error de fechas apareció en una de tres mediciones, y el modelo ignora la temperatura | Los casos críticos se corren 3 veces y se informa cuántas pasaron | Dar por bueno un total de una corrida |
| P-11 | Publicar no exige que pasen las pruebas: la app se despliega desde `master` | **CI/CD:** GitHub Actions corre las pruebas en cada pull request, con PostgreSQL, y revisa las dependencias con fallas conocidas. Las claves las frena GitHub antes de subirlas (*push protection*). `master` solo acepta cambios aprobados. Al unirlos se publica la app y se comprueba que responda. Volver atrás es revertir el commit | Medir con Gemini en cada subida: gasta el cupo y da resultados variables. Queda como paso manual |

## No por ahora

| N.º | Límite | Motivo | Se revisa si |
|---|---|---|---|
| P-14 | Un SQL válido puede no ser lo que se preguntó | Ningún sistema lo elimina. Se reduce con la evaluación, y se puede notar porque se muestran la consulta, las filas y el período | Aparece un tipo de error que se repite |
| P-15 | La búsqueda en manuales no combina palabras exactas ni descarta fragmentos lejanos | Son tres PDF y aprueba todos los casos. Un umbral elegido hoy sería arbitrario | Falla un caso de manuales o se suman documentos |
| P-16 | Las conversaciones se pierden al reiniciar | Guardarlas exige un rol que escriba, y el agente es de solo lectura por diseño | Se hace la unión con la telemetría. La memoria: si hay miles de conversaciones entre reinicios |
| P-17 | La descripción de los datos se lee una vez y no se renueva | Los datos de ejemplo no cambian: hoy no resuelve nada | Se hace la unión: ahí es obligatorio |
| P-18 | Cada consulta abre una conexión nueva | Local tarda unos 32 ms, contra varios segundos de la respuesta. Falta medirlo contra la base en la nube | Pesa más del 10 % de la respuesta, o hay varios usuarios a la vez |
| P-19 | MCP sin autenticación | Solo funciona dentro de la misma PC, donde no se expone | Se publica en una red |
| P-20 | Cambiar a otro modelo si Gemini está saturado | Cambia la calidad sin que el usuario lo sepa. Ya reintenta | Las caídas molestan en el uso real |
| P-21 | El agente llama `P-101` a un equipo y la telemetría, `equipo-10` | No hay forma de saber que son el mismo. No afecta al agente solo | Se hace la unión: hay que resolverlo primero |
| P-31 | Con telemetría en vivo no se guardan respuestas | La misma pregunta cambia de respuesta a cada momento | Se hace la unión: guardar solo las de manuales |
| P-32 | El tope por visita vuelve a cero al recargar la página | Frena el uso descuidado, no a quien quiera agotar el cupo. Evitarlo pide cuentas o guardar direcciones IP | Alguien lo agota a propósito |

## Resuelto

| N.º | Problema | Solución | Cómo se comprobó |
|---|---|---|---|
| P-22 | "El mes pasado" daba a veces el número de otro mes, sin avisar | El código calcula las fechas, la respuesta nombra el período y no se usa el reloj del servidor | Con Gemini, 6 respuestas correctas de 6. Pruebas en `test_graph_sql.py` |
| P-23 | El caso `edge-05` aprobaba un número equivocado | Compara el número con la base | Las respuestas guardadas dan el resultado que corresponde |
| P-24 | El modo con herramientas no combinaba la base con los manuales | El modelo declara qué fuentes necesita y el código controla que las consulte | Con Gemini: los 3 casos originales pasaron de 1 a 3 aprobados, y los 4 nuevos aprobaron |
| P-25 | Una tabla prohibida se podía leer usando su nombre en un `WITH`, o con `query_to_xml` | El validador distingue un `WITH` de una tabla y bloquea esas funciones | Commit `b3253c9`, con pruebas |
| P-26 | Sin base, las pruebas se saltean y el resultado parece bueno | En CI fallan (`EXIGIR_BASE`) | Probado con la base apagada |
| P-06 | Un error técnico puede mostrar el servidor o el usuario de la base | Mensaje general con un **código de error**, y el detalle en el registro con ese mismo código | `test_errors.py` |
| P-07 | Si el resultado se recorta, no dice cuántas filas hay | Contarlas solo cuando hubo recorte | `test_tools_db.py` |
| P-12 | El validador prohíbe una lista de funciones, y siempre puede faltar una | Al revés: **una lista de las permitidas**. Incluye `generate_series`. Costo: una función útil que falte se rechaza, y el modelo la corrige | `test_sql_guard.py`. Las 142 consultas guardadas de mediciones anteriores siguen pasando |
| P-13 | Una celda puede traer cualquier tamaño | Tope de letras por celda y del total, con aviso de recorte. También en el largo de la pregunta | `test_tools_db.py` |
| P-27 | Un `WITH "Pg_roles"` con comillas y mayúscula abría la tabla `pg_roles`, y lo mismo con cualquier otra que el rol pueda leer | El validador compara los nombres como PostgreSQL: con comillas no se pasan a minúscula | Lo encontró la revisión del 31/12. `test_sql_guard.py` |
| P-28 | El resultado entero viajaba a la memoria aunque se mostraran 50 filas | Cursor del servidor: solo viajan las filas pedidas | 300.000 filas con menos de 5 MB, en `test_tools_db.py` |
| P-29 | Con dos columnas del mismo nombre, una desaparecía sin aviso | La segunda pasa a llamarse `nombre_2` | `test_tools_db.py` |
| P-30 | `'today'` como texto usaba el reloj del servidor | Se rechaza igual que `now()` | `test_tools_db.py` |
| P-33 | Una prueba usaba la clave de Gemini de la PC sin que se notara, y fallaba en GitHub | Las pruebas corren siempre sin clave, aunque el `.env` la tenga | Lo encontró la primera corrida en GitHub. Copia limpia, sin `.env` |
| P-34 | `pypdf`, y `pillow` y `orjson`, que llegan con otros paquetes, tenían fallas de seguridad conocidas | Se actualizaron `streamlit`, `reportlab`, `langsmith` y `pypdf`. Queda una de `pillow` sin arreglo publicado, en una función que el proyecto no usa: se exceptúa por su número en `ci.yml` | `pip-audit` y las 345 pruebas con las versiones nuevas |
| P-35 | En dos tablas de los manuales las columnas se tocaban, y con `pypdf` 7 las celdas se leían pegadas ("sensor24 horas") | Los PDF se rehicieron con cada columna del ancho de su texto. `pypdf` 7 además deja cada fila en una línea, con la tarea junto a su frecuencia | Mismo texto y mismas páginas que antes. `test_chunking.py`. **Falta cargarlos con Gemini y medir** |
| P-36 | Al publicar, la app iba a descartar los ejemplos guardados sin avisar: la base de la nube tiene el texto viejo de los manuales, que entra en la huella | Cargar los manuales en Neon antes de unir a `master`, y comprobarlo con `build_examples.py --check` contra esa base. Pasos en `docs/guia-tecnica.md`, "Publicar una versión nueva" | Con dos bases locales: con el volcado viejo la huella no coincide, y al recargar los manuales sí. **Falta hacerlo en Neon** |
| P-37 | El evaluador daba por buena una respuesta equivocada con la misma parte entera: para 10,4 aceptaba "10,63" | No acepta un número seguido de más decimales | `test_eval_helpers.py`. Ninguna de las 365 comprobaciones guardadas que habían aprobado cambia |
| P-38 | Ante "¿cuánto costó la reparación?" contaba la reparación y la marcaba con respaldo. Ante "¿cuántas más?" daba los dos números sin la resta | El modelo lista cada dato pedido y el código deduce si respondió. Si falta una cuenta, la pide una vez a la base: dos llamadas más, solo en ese caso | `test_tools.py`. Con Gemini, 9 de 9 en diferencias nuevas |
| P-39 | **Abierto.** Ante un dato que no existe, a veces responde con uno parecido: "la autorizó" por el técnico asignado | Qué es cada columna va junto a las filas, seguido desde la consulta hasta la base (`sql_meaning.py`), y el modelo razona antes de redactar (unos 3 segundos más, sin llamadas de más) | `eval/parecidos.py`: de 6 de 15 a 15 de 16 en las mismas preguntas. **Con la base mejoró; con los manuales queda un caso: toma el umbral de alarma por lo que "soporta" el equipo** |
