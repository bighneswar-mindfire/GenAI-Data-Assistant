# Local GenAI Data Assistant

A fully local GenAI assistant that answers questions over your own documents (RAG) and
structured business data (SQL) — no data leaves your machine. Built with FastAPI,
LangGraph, Ollama, Qdrant, and Postgres.

## Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) installed and running
  (includes Docker Compose v2)
- ~6GB free disk space (container images + the `llama3.2` and `nomic-embed-text` models)

## Quick start

```bash
# 1. Build and start everything (API, Postgres, Qdrant, Ollama)
docker compose up -d --build

# 2. Pull the local models into the Ollama container (one-time, ~2.3GB total)
docker compose exec ollama ollama pull llama3.2
docker compose exec ollama ollama pull nomic-embed-text

# 3. Confirm everything is healthy
curl http://localhost:8000/health
# {"status":"ok","services":{"postgres":"ok","qdrant":"ok","ollama":"ok"}}
```

The Postgres container seeds itself automatically on first start (`customers`,
`products`, `orders` sample data — see `data/seed/`). No manual DB setup needed.

### Ingest the sample documents

```bash
for f in data/documents/*; do
  curl -X POST http://localhost:8000/documents/ingest -F "file=@$f"
done
```

(PowerShell: `Get-ChildItem data/documents | ForEach-Object { curl.exe -X POST http://localhost:8000/documents/ingest -F "file=@$($_.FullName)" }`)

### Try it

```bash
# Document question
curl -X POST http://localhost:8000/chat -H "Content-Type: application/json" \
  -d '{"message": "What is the company'"'"'s leave policy?"}'

# Database question
curl -X POST http://localhost:8000/chat -H "Content-Type: application/json" \
  -d '{"message": "Which are the top 5 customers by revenue?"}'

# Combined question
curl -X POST http://localhost:8000/chat -H "Content-Type: application/json" \
  -d '{"message": "What is the refund policy and how much was refunded last month?"}'
```

Full endpoint reference, request/response shapes, and error codes: **[docs/API.md](docs/API.md)**.
Interactive docs are also available at `http://localhost:8000/docs` (Swagger UI) once running.

## Services

| Service | Port | Purpose |
|---------|------|---------|
| `api` | 8000 | FastAPI app |
| `postgres` | 5432 | Business data (`customers`/`products`/`orders`) + internal app state |
| `qdrant` | 6333 | Vector store for document embeddings |
| `ollama` | 11434 | Local LLM runtime (chat + embedding models) |

## Configuration

Copy `.env.example` to `.env` to override defaults for **local (non-Docker) development**.
When running via `docker compose`, configuration is already set via `environment:` in
`docker-compose.yml` and there's nothing to change for a default run.

## Running the API locally (without Docker)

Useful for faster iteration on the API code itself, while still using Dockerized
Postgres/Qdrant/Ollama:

```bash
docker compose up -d postgres qdrant ollama
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt   # .venv/bin/pip on macOS/Linux
.venv/Scripts/python -m uvicorn app.main:app --reload   # .venv/bin/python on macOS/Linux
```

## Running tests

```bash
docker compose up -d postgres qdrant ollama   # integration tests need live services
.venv/Scripts/pip install pytest
.venv/Scripts/python -m pytest tests/ -v
```

Tests that need a live service (Postgres/Qdrant/Ollama) skip automatically if those
aren't reachable, so `pytest tests/` also works with no services running — you'll just
get fewer tests executed.

## Stopping

```bash
docker compose down        # stop containers, keep data (Postgres/Qdrant/Ollama volumes)
docker compose down -v     # stop and wipe all data, including pulled models
```

## Project structure

```
app/
  routers/        FastAPI endpoints (health, documents, chat)
  rag/             Document loading, chunking, embeddings, Qdrant storage, RAG answers
  sql_agent/       Schema-aware NL-to-SQL generation, validation, execution, logging
  router/          LangGraph router: classifies & routes to RAG / SQL / both
  conversation.py  Postgres-backed chat history
  store.py         Postgres-backed document metadata
data/
  documents/       Sample documents for ingestion
  seed/            Postgres schema + seed data (auto-run on first container start)
docs/
  API.md           Full API reference
tests/             Unit + integration test suite
```

## Known limitations

- SQL generation runs on a small local model (`llama3.2`, 3B parameters) and can
  occasionally produce imprecise SQL for ambiguous or compound questions. This is a
  capability ceiling of running fully local/offline, not a routing bug — the agent
  retries once via self-correction before surfacing a graceful error.
- `requirements.txt` has no version pins, so a fresh `docker compose build` can pull
  newer package versions than your local dev environment has. If something that worked
  locally fails only in the container, this is the first thing to check.
