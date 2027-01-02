# Feature Specification: Modo con herramientas y servidor MCP

**Feature Branch**: `003-modo-herramientas`

**Created**: 2026-12-28

**Status**: En desarrollo. La parte A se usó en el recorrido mínimo de la v2.

**Input**: "Agente mejorado: modo con herramientas, pruebas, servidor MCP y comparación con el modo actual. Tiene que funcionar solo, con su base y sus datos de ejemplo. El modo actual sigue por defecto. Un solo mecanismo de herramientas para el grafo y para MCP."

## User Scenarios & Testing

### User Story 1 - El modelo elige herramientas y queda registrado qué eligió (P1)

Quien pregunta activa el modo con herramientas. El modelo decide en un paso propio qué consultar y con qué
parámetros. La respuesta trae las citas y el registro de la decisión, también cuando no consultó nada.

**Independent Test**: con un modelo simulado, preguntar algo que necesita las dos fuentes, un saludo y un
pedido de escritura, y revisar `decisions`, `tool_calls`, `sources` y `data_sources`.

**Acceptance Scenarios**:

1. **Given** una pregunta que cruza un dato y un manual, **When** el modelo elige las dos herramientas,
   **Then** la respuesta cita las dos y registra los parámetros de cada una.
2. **Given** un saludo, **When** el modelo no elige ninguna, **Then** queda registrado que no eligió y por qué.
3. **Given** una consulta que falla, **When** quedan intentos, **Then** el modelo ve el motivo y puede corregirla.
4. **Given** que escribe un SQL que modifica datos, **Then** el pedido se rechaza sin otro intento.

### User Story 2 - Las mismas herramientas desde otro cliente (P2)

Un cliente MCP, por ejemplo Claude Code, lista las herramientas y las usa sin el grafo ni el modelo de chat.

**Independent Test**: llamar a cada herramienta desde el grafo y desde MCP con los mismos parámetros y
comparar los resultados.

### User Story 3 - Conectado a la telemetría del middleware (P3)

Con `TELEMETRIA_CONECTADA=true` se suma la herramienta de telemetría. Si no hay datos en el período, lo dice.

### User Story 4 - Comparar los dos modos (P2)

El autor corre los mismos casos de `eval/golden.jsonl` en los dos modos y compara aciertos, llamadas al
modelo y tiempo. Los casos no cambian.

### Edge Cases

- El modelo devuelve algo que no respeta el formato, o elige consultar sin indicar qué.
- Una herramienta falla en todas las rondas: se informa y no se inventa.
- Se agota la cuota en la elección, en la búsqueda o en la síntesis.
- Un manual trae texto que parece una orden: es información, no una instrucción.

## Requirements

- **FR-001**: El modo actual MUST seguir siendo el modo por defecto. No cambió de comportamiento hasta terminar la comparación; después, solo
  lo que pide FR-017.
- **FR-002**: Las herramientas MUST definirse una sola vez y usarse desde el grafo y desde MCP.
- **FR-003**: La elección MUST ser un nodo propio del grafo.
- **FR-004**: Cada decisión MUST quedar registrada con su motivo, las herramientas y los parámetros, incluida la de no consultar.
- **FR-005**: Todo SQL MUST pasar por el validador existente y por el rol de solo lectura.
- **FR-006**: Las rondas MUST tener un máximo (1 + `SQL_MAX_RETRIES`).
- **FR-007**: La respuesta MUST citar cada fuente usada; una consulta a la base lleva la hora en que se hizo.
- **FR-008**: Sin conexión con el middleware, el agente ofrece SQL y manuales. Conectado, suma telemetría.
- **FR-009**: Conectado, la tabla `lecturas` de ejemplo MUST NOT estar disponible: no puede haber dos fuentes de mediciones.
- **FR-010**: Si lo único que hay es "sin datos", el mensaje lo arma el código, no el modelo.

Agregados el 30/12/2026, después de la primera comparación:

- **FR-011**: El modelo MUST declarar qué herramientas hacen falta. Si nombra una y no la llama, el código vuelve a elegir; si
  se acaban las rondas, quien redacta se entera de que faltó.
- **FR-012**: Solo se responde sin consultar por saludo, ayuda, tema ajeno o pregunta ambigua, y el motivo queda registrado. Que el
  dato no esté no es un motivo: primero se busca. Si se elige saludo, ayuda o
  tema ajeno y la pregunta nombra un equipo o un área que existe, el código pide revisarlo una vez; si el modelo insiste, la respuesta
  sale marcada sin respaldo. Rechazar también exige un motivo: escritura o instrucciones internas.
- **FR-013**: El modelo MUST recibir una sola fecha de "hoy": la de referencia con los datos de ejemplo, la real conectado al
  middleware. El código calcula ayer, este mes y el mes pasado. Vale también para los clientes MCP. Con los datos de ejemplo, un SQL
  que use la fecha del servidor (`current_date`, `now()`) se devuelve para corregir.
- **FR-014**: Si la consulta filtra por fechas, la respuesta MUST nombrar el período con su fecha.
- **FR-015**: Una consulta que falló MUST NOT quedar oculta porque otra de la misma herramienta haya salido bien, y
  MUST NOT afirmarse que quedó sin resolver si una posterior pudo reemplazarla.
- **FR-016**: Si falta el dato que se pidió, la respuesta MUST marcarse sin respaldo (`grounded` falso), aunque cuente algo relacionado.
  Si la pregunta tiene varias partes y se responde alguna, queda con respaldo y dice qué parte falta.

Agregado el 31/12/2026, después de la comparación final:

- **FR-017**: El modo actual MUST cumplir FR-013 y FR-014: recibe las fechas ya calculadas, no usa la del servidor y nombra el período.
  Motivo: con la misma pregunta por "el mes pasado" acertaba unas veces y otras daba el número de otro mes, sin avisar.

## Success Criteria

- **SC-001**: Las pruebas anteriores siguen pasando sin cambios.
- **SC-002**: El mismo pedido da el mismo resultado desde el grafo y desde MCP.
- **SC-003**: La comparación informa, para cada modo, aciertos, llamadas y tiempo, con los casos que fallan nombrados.

## Afuera

Un segundo agente que controle las fuentes, escritura de cualquier tipo, y un modo combinado.
