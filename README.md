# AI Agent for an Industrial Plant

**[Live demo](https://telemetry-sql-agent.streamlit.app/)** · [Leer en español](README.es.md)

**Ask the plant in your own words, and get an answer that shows where each fact came from.**

`Python` · `AI agents` · `LangGraph` · `LLM (Gemini)` · `RAG` · `Text-to-SQL` · `PostgreSQL` · `pgvector` · `MCP` · `LangSmith` · `LLM evaluation` · `Docker` · `CI/CD`

- **Decides where to look:** the database, the PDF manuals, both or neither.
- **Cannot change anything:** it only reads, enforced by four barriers that do not depend on the model.
- **Measured:** 43 of 43 test questions passed, and 8 of 8 in a set that was never used to tune it.

![The agent combining data from the database with a PDF procedure](docs/informe/capturas/03-pregunta-combinada.jpg)

**Try asking** (in English or Spanish):
- Which technician closed the most work orders?
- What procedure applies to the last vibration alarm of compressor C-201?
- Delete all the alarms. *(It should refuse.)*

The demo runs on free hosting: if it is asleep, wake it up with the button. The first answer takes a little longer.

## The idea

People in maintenance need to know which machine had the most alarms, or what to do about a critical one. The answer exists, but it is split between a database that takes SQL and manuals that someone has to read.

This agent brings them together. It understands the question, decides where to look, writes the query, finds the page in the manual, and answers using only what it found.

## Architecture

```mermaid
flowchart LR
    U[Question] --> R{Agent<br/>picks the source}
    R -->|data| S[Generates SQL]
    S --> V[Validator]
    V --> D[(PostgreSQL<br/>read-only)]
    R -->|procedures| B[Semantic<br/>search]
    B --> P[(PDF manuals<br/>pgvector)]
    D --> A[Answer<br/>with its sources]
    P --> A
```

| Decision | What it solves |
|---|---|
| **Security does not depend on the model** | A SQL validator, a database user that can only read, read-only transactions, and time and row limits |
| **Answers backed by evidence** | Shows the SQL it ran and cites file and page. It is designed to say it does not know when the data is not there |
| **Evaluation without an LLM as judge** | Each answer is compared with a reference query or with the right page of the manual |
| **Everything can be traced** | LangSmith records each decision the agent made and how long it took |
| **Spec before code** | Every change starts with a specification and the criteria to check it |

## Results

| Test | Result |
|---|---|
| Main set: data, manuals, malicious requests and questions with no answer | 43 of 43 |
| Same set, same day, in LangSmith | 42 of 43 |
| Held-out set, run only once | 8 of 8 |
| Automated tests | 438, on every pull request |

The first three were measured in October 2026, with `gemini-3.5-flash-lite`. Details (in Spanish) in the [results](eval/results/latest.md).

## Where it is going

This agent is part of an AI agent platform for industry.

| Stage | What it adds | Status |
|---|---|---|
| **1. Get the data there** | [A telemetry pipeline](https://github.com/Mind-fever/Industrial-telemetry-data-pipeline) that collects data from the machines and does not lose it if the database goes down | Done |
| **2. Ask it questions** | This repository | Working. In development: a version that picks its own tools and connects through MCP |
| **3. Ask about live data** | The agent connected to the pipeline | Next step |
| **4. Let the system speak up** | An agent that detects a problem and proposes what to do, with a person approving it | Planned |

## Run it locally

You need Python 3.11 or later, Docker and a Gemini API key. The free tier is enough.

```bash
python -m venv .venv
.venv\Scripts\activate               # Windows. On Linux and macOS: source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
cp .env.example .env                 # then fill in GEMINI_API_KEY

docker compose up -d db
python scripts/setup_db.py           # tables and read-only user
python scripts/seed.py               # sample data
python scripts/ingest_docs.py        # manuals

streamlit run app/streamlit_app.py
```

Configuration, evaluation, cloud deployment and troubleshooting (in Spanish): [technical guide](docs/guia-tecnica.md).

## Scope

This is a proof of concept: the plant, the data and the manuals are fictional. Like any language model, it can be wrong. That is why every answer shows where it came from.

## About the project

It started as the final assignment of an AI Engineering course in Informatics Engineering (UCSE, Rafaela, Argentina). The [specifications](specs/) show how it grew, and [problems and decisions](docs/problemas-y-decisiones.md) covers what failed and how it was solved (both in Spanish).

**Santiago Martinez** · [LinkedIn](https://linkedin.com/in/santiago-n-martinez) · [GitHub](https://github.com/Mind-fever)
