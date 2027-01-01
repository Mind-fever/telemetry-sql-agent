# 005. Ficha y límites de cada equipo con telemetría

## Por qué

Conectado a un pipeline, el agente ve equipos como `equipo-10`. No sabe qué máquina es, y una vez le aplicó los límites que el manual
da para motores y bombas sin que nada dijera que era uno. No se arregla con un prompt: falta el dato.

## Qué se quiere

Preguntar por `M-309` y recibir su medición en vivo, con su ficha y comparada con **su** límite. Si no se sabe qué máquina es, decirlo.

## Requisitos

- **FR-001**: Si existe la tabla `telemetria.equipos` (`activo`, `codigo`), dice qué equipo de la planta es cada uno con telemetría. La crea
  y la carga quien conecta los dos sistemas, no el agente.
- **FR-002**: `consultar_telemetria` acepta los dos nombres, `equipo-10` y `M-309`, y da el mismo resultado. `m309` vale por `M-309`.
- **FR-003**: El resultado trae la ficha (código, nombre, tipo, área y estado) y los límites de esa variable, que salen de `sensores`.
- **FR-004**: La comparación con el límite la hace el código, con las unidades convertidas: 1 bar son 100 kPa. Si las unidades no se pueden
  convertir, no compara y lo dice. Un valor igual al límite cuenta como superado, como dice la descripción de `sensores`.
- **FR-005**: Un equipo que no está en la tabla sale "sin ficha", con la aclaración de que no se conocen su tipo ni sus límites.
- **FR-006**: Un equipo de la planta que no tiene telemetría se informa así. No se dice que no existe.
- **FR-007**: Sin la tabla, el agente funciona igual que antes.
- **FR-008**: El grafo y el servidor MCP devuelven lo mismo.

## Criterios

- **SC-001**: 150 kPa contra un límite de 8,5 bar da "normal". 81 °C contra 80 da "alerta". 95 contra 95 da "critica".
- **SC-002**: Por `equipo-10` y por `M-309` el resultado es idéntico.
- **SC-003**: La prueba de punta a punta del pipeline pasa completa sin la tabla. Con la tabla, los equipos registrados dan su ficha y los demás salen sin ficha, con mediciones que llegaron por el pipeline.
- **SC-004**: Las pruebas que ya había siguen pasando, sin cambiarlas.

Nada de esto usa Gemini. Si el modelo aprovecha bien la ficha se mide después, con preguntas reales.

## Afuera

Disparar alarmas, guardar datos y límites mínimos: la base solo tiene máximos.

## Decisiones

- **La aclaración va en el resultado, al lado del dato, y no en el prompt.** Ahí el modelo la relaciona mejor (P-39), y el prompt de los otros
  casos no cambia.
- **Los límites del equipo, no los del manual.** El manual da valores de referencia por tipo; `sensores` tiene los de cada equipo.
