# Industrial AI Agent (SQL + RAG)

**[Live demo](https://telemetry-sql-agent.streamlit.app/)** · [Leer en español](README.es.md)

An AI agent that answers plain-language questions, in Spanish or English, about an industrial plant. For each question it decides on its own which source to use: a relational database (with SQL it generates), PDF manuals (with RAG), both or neither.

It is meant for maintenance and operations teams, who need to know which machine had the most alarms, or what to do about a critical one, without writing SQL or searching through manuals.

> The demo runs on free hosting. If it is asleep, click the button to wake it up; the first question may take a little longer. The plant and all its data are fictional.

![The agent combining data from the database with a PDF procedure](docs/informe/capturas/03-pregunta-combinada.jpg)

**Try asking:**
- Which technician closed the most work orders?
- How many critical alarms did pump P-101 have in September?
- Delete all the alarms. *(It should refuse.)*

## How it works

```text
question
   |
[router]  decides: sql | docs | both | none | refuse
   |
[sql_generate] -> [sql_validate] -> [sql_execute]    (on failure, retries with the reason, up to 2 times)
   |
[retrieve]    closest PDF fragments (pgvector, cosine distance)
   |
[synthesize]  answers in the language of the question, using only the evidence, citing file and page
```

Each route uses only the steps it needs. `none` and `refuse` answer directly, without querying any source.

An experimental second mode (`MODO_AGENTE=herramientas`, off by default) lets the model choose among tools in its own
graph step. The same tools are also available to other clients through an MCP server
(`python -m telemetry_agent.mcp_server`). In the December 31 comparison, 66 cases and one run per mode, both modes passed 65.
See `specs/003-modo-herramientas/`.

## Key design decisions

**Read-only by design, in four independent layers.** A prompt is not a security control, so none of these depend on the model behaving well:

1. A SQL validator accepts only a `SELECT` over allowed tables.
2. The database role has read permission only.
3. Every transaction opens in read-only mode.
4. Every query has a timeout and a row limit.

**Answers based on evidence.** The agent cites the file and page it used, and the app shows the SQL it ran. If the sources do not contain the answer, it is designed to say so.

**Deterministic evaluation.** No LLM acts as a judge. For data questions, the evaluator runs a reference query and compares the results. For document questions, it checks the cited file and page.

## Evaluation results

| Test set | Result |
|---|---|
| Main set, local evaluator | 43 of 43 |
| Main set, LangSmith experiment on the same day | 42 of 43 |
| Held-out set, never used to tune the prompts, run once | 8 of 8 |
| Automated tests | 210 passing |

The case that failed in LangSmith was a question with no supporting evidence: the answer was correct, but the agent did not search the sources first.

Evaluation results from October 14 and 15, 2026, with `gemini-3.5-flash-lite`; the test count is from December 31. Details in [`eval/results/`](eval/results/). The main set covers data, document and combined questions, write requests that must be refused, unsupported questions, edge cases and a follow-up.

## Stack

| Area | Technology |
|---|---|
| Agent | Python, LangGraph, Gemini |
| Data and retrieval | PostgreSQL, pgvector |
| Evaluation and tracing | LangSmith, pytest |
| Interface | Streamlit |
| Deployment | Streamlit Community Cloud, Neon |
| Process | Spec-Driven Development with GitHub Spec Kit |

## Run it locally

You need Python 3.11 or later, Docker and a Gemini API key (the free tier is enough). A LangSmith key is optional and enables tracing.

```bash
# 1. Environment
python -m venv .venv
.venv\Scripts\activate               # Windows. On Linux and macOS: source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
cp .env.example .env                 # then fill in GEMINI_API_KEY

# 2. Database
docker compose up -d db              # PostgreSQL 16 with pgvector
python scripts/setup_db.py           # creates the tables and the read-only role
python scripts/seed.py               # loads the synthetic data
python scripts/ingest_docs.py        # splits the PDFs and stores their embeddings

# 3. Run
streamlit run app/streamlit_app.py

# 4. Test and evaluate
python -m pytest                     # does not use the model
python eval/run_eval.py              # runs the 43 main cases
```

Environment variables, cloud deployment and troubleshooting are covered in the [Spanish README](README.es.md).

## Project structure

| Path | Contents |
|---|---|
| `src/telemetry_agent/` | Agent: graph, SQL validation, retrieval |
| `app/` | Chat interface |
| `eval/` | Test cases, evaluators and results |
| `specs/` | Specifications, plans and tasks for each feature |
| `tests/` | Automated tests |
| `docs/informe/` | Technical report and screenshots (in Spanish) |

## About the project

I built this agent for the AI Engineering course of my engineering degree. It follows the theme of my final degree project, a middleware that integrates telemetry from industrial equipment. That project is about how the data arrives; this one explores how people can query it.

**Next step:** connect the agent to the telemetry stored by that middleware.

**Author:** Santiago Martinez · [LinkedIn](https://linkedin.com/in/santiago-n-martinez) · [GitHub](https://github.com/Mind-fever)
