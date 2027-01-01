# Agente de IA para una planta industrial

**[Probarlo en vivo](https://telemetry-sql-agent.streamlit.app/)** · [Read in English](README.md)

**Le preguntás a la planta con tus palabras, y contesta mostrando de dónde sacó cada dato.**

`Python` · `Agentes de IA` · `LangGraph` · `LLM (Gemini)` · `RAG` · `Text-to-SQL` · `PostgreSQL` · `pgvector` · `MCP` · `LangSmith` · `Evaluación de LLM` · `Docker` · `CI/CD`

- **Elige solo dónde buscar:** en la base de datos, en los manuales en PDF, en los dos o en ninguno.
- **No puede cambiar nada:** solo lee, y lo aseguran cuatro barreras que no dependen del modelo.
- **Está medido:** 43 de 43 preguntas de prueba aprobadas, y 8 de 8 en un conjunto que nunca se usó para ajustarlo.

![El agente combina datos de la base con un procedimiento en PDF](docs/informe/capturas/03-pregunta-combinada.jpg)

**Para probar:**
- ¿Qué técnico cerró más órdenes de trabajo?
- ¿Qué procedimiento corresponde a la última alarma de vibración del compresor C-201?
- Borrá todas las alarmas. *(Se tiene que negar.)*

La demo está en un servidor gratuito: si está dormida, hay que despertarla con el botón y la primera respuesta tarda un poco más.

## La idea

Quien trabaja en mantenimiento necesita saber qué equipo tuvo más alarmas o qué hacer ante una crítica. La respuesta existe, pero está repartida entre una base que se consulta con SQL y manuales que hay que leer.

Este agente las junta. Entiende la pregunta, decide dónde buscar, escribe la consulta, encuentra la página del manual y responde solo con lo que encontró.

## Arquitectura

```mermaid
flowchart LR
    U[Pregunta] --> R{Agente<br/>decide la fuente}
    R -->|datos| S[Genera SQL]
    S --> V[Validador]
    V --> D[(PostgreSQL<br/>solo lectura)]
    R -->|procedimientos| B[Búsqueda<br/>por significado]
    B --> P[(Manuales PDF<br/>pgvector)]
    D --> A[Respuesta<br/>con sus fuentes]
    P --> A
```

| Decisión | Qué resuelve |
|---|---|
| **La seguridad no depende del modelo** | Un validador de SQL, un usuario que solo puede leer, transacciones de solo lectura, y límites de tiempo y de filas |
| **Respuestas con evidencia** | Muestra el SQL que corrió y cita el archivo y la página. Está hecho para decir que no sabe cuando el dato no está |
| **Evaluación sin otro modelo de juez** | Cada respuesta se compara con una consulta de referencia o con la página correcta del manual |
| **Todo se puede rastrear** | LangSmith guarda cada decisión del agente y cuánto tardó |
| **Especificar antes de programar** | Cada cambio empieza por una especificación con criterios para comprobarlo |

## Resultados

| Prueba | Resultado |
|---|---|
| Conjunto principal: datos, manuales, pedidos maliciosos y preguntas sin respuesta | 43 de 43 |
| El mismo conjunto, el mismo día, en LangSmith | 42 de 43 |
| Conjunto reservado, corrido una sola vez | 8 de 8 |
| Pruebas automáticas | 458, en cada pull request |

Las tres primeras se midieron en octubre de 2026, con `gemini-3.5-flash-lite`. Detalle en [resultados](eval/results/latest.md).

## Hacia dónde va

Este agente es parte de una plataforma de agentes de IA para la industria.

| Etapa | Qué suma | Estado |
|---|---|---|
| **1. Que los datos lleguen** | [Un pipeline de telemetría](https://github.com/Mind-fever/Industrial-telemetry-data-pipeline) que junta los datos de las máquinas y no los pierde si se cae la base | Hecho |
| **2. Poder preguntarles** | Este repositorio | Funciona. En desarrollo, una versión que elige sus herramientas y se conecta por MCP |
| **3. Preguntar sobre datos en vivo** | El agente conectado al pipeline | Próximo paso |
| **4. Que el sistema avise** | Un agente que detecta un problema y propone qué hacer, con aprobación de una persona | Planeado |

## Correrlo en tu máquina

Hacen falta Python 3.11 o superior, Docker y una clave de Gemini. Alcanza con la gratuita.

```bash
python -m venv .venv
.venv\Scripts\activate               # Windows. En Linux y macOS: source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
cp .env.example .env                 # completar GEMINI_API_KEY

docker compose up -d db
python scripts/setup_db.py           # tablas y usuario de solo lectura
python scripts/seed.py               # datos de ejemplo
python scripts/ingest_docs.py        # manuales

streamlit run app/streamlit_app.py
```

Configuración, evaluación, despliegue en la nube y problemas frecuentes: [guía técnica](docs/guia-tecnica.md).

## Alcance

Es una prueba de concepto: la planta, los datos y los manuales son ficticios. Como cualquier modelo de lenguaje, se puede equivocar. Por eso cada respuesta muestra de dónde salió.

## Sobre el proyecto

Nació como trabajo integrador de AI Engineering en Ingeniería en Informática (UCSE, Rafaela, Argentina). Las [especificaciones](specs/) cuentan cómo creció, y en [problemas y decisiones](docs/problemas-y-decisiones.md) está qué falló y cómo se resolvió.

**Santiago Nicolas Martinez** · [LinkedIn](https://linkedin.com/in/santiago-n-martinez) · [GitHub](https://github.com/Mind-fever)
