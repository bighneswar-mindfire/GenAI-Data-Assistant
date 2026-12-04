# Local GenAI Data Assistant

A GenAI assistant that answers questions over your own documents (RAG) and
structured business data (SQL) — fully local by default (no data leaves your machine), with an
optional hosted chat model (Groq). Built with FastAPI,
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

## Using Groq instead of the local chat model

The default 3B local model is weak at SQL generation and routing. To use a hosted model on
Groq's free tier, get a key at [console.groq.com](https://console.groq.com) and set in `.env`
(docker compose reads it automatically):

```
LLM_PROVIDER=groq
GROQ_API_KEY=<your key>
GROQ_MODEL=openai/gpt-oss-120b   # any chat model your key can use; check the console's Limits page
```

- Only the **chat** model moves. **Embeddings still run on Ollama**, so the `ollama` service and
  `nomic-embed-text` are still required for ingestion and search.
- **Privacy:** with Groq, question text, retrieved document chunks and SQL result rows are sent to
  Groq. The "no data leaves your machine" guarantee only holds with `LLM_PROVIDER=ollama`.
- Free tiers are rate-limited. One `/chat` makes 2-5 model calls (contextualize, classify, then
  RAG and/or SQL generate + answer), and a 429 surfaces as a graceful "couldn't answer" message.
- Which models you can use depends on your Groq account: the Llama models were not available to a
  free key (404 `model_not_found`). List yours with
  `curl -H "Authorization: Bearer $GROQ_API_KEY" https://api.groq.com/openai/v1/models`.
- With Groq the router classifier uses JSON-schema structured output (the forced tool call that
  works on Ollama is rejected by some Groq models).

## MCP server

The assistant is also an [MCP](https://modelcontextprotocol.io) server, so Claude Desktop,
Claude Code, Cursor, etc. can use your documents and database directly. All tools are
read-only except `ask_assistant`, which stores the exchange in chat history.

| Tool | What it does |
|------|--------------|
| `search_documents(query, top_k=4)` | Raw semantic-search chunks (filename, text, score) — no LLM summarising |
| `get_database_schema()` | Tables, columns and CHECK constraints of the business DB |
| `run_sql(query)` | One read-only `SELECT`; 10s timeout, max 200 rows (`truncated` flag) |
| `list_documents(limit, offset)` | Ingested document metadata |
| `ask_assistant(message, session_id?)` | The full routed pipeline (same as `POST /chat`), on the local 3B model |

Resource: `schema://database` (live schema). The tools are designed so a capable client model
can use `search_documents` + `run_sql` itself rather than relying on the local model.

**HTTP** (streamable HTTP at `http://localhost:8000/mcp`, served by the same container):

```bash
# optional but recommended: set MCP_API_KEY in .env (docker compose passes it through)
claude mcp add --transport http genai-assistant http://localhost:8000/mcp   --header "Authorization: Bearer <MCP_API_KEY>"
```

**stdio** (Claude Desktop etc. — runs the server as a local process against the Dockerized
services; paths below are for Windows, use `.venv/bin/python` elsewhere):

```json
{
  "mcpServers": {
    "genai-assistant": {
      "command": "D:/Python/FastApi/.venv/Scripts/python.exe",
      "args": ["-m", "app.mcp_server"],
      "cwd": "D:/Python/FastApi"
    }
  }
}
```

If your client ignores `cwd`, pass `DATABASE_URL`, `QDRANT_URL` and `OLLAMA_BASE_URL` in an
`"env"` block instead (settings otherwise load from `.env` in the working directory).

| Setting | Default | Purpose |
|---------|---------|---------|
| `MCP_ENABLED` | `true` | Mount `/mcp` on the API |
| `MCP_API_KEY` | *(empty)* | If set, `/mcp` requires `Authorization: Bearer <key>`. Empty = open (a warning is logged) |
| `MCP_ALLOWED_HOSTS` | `localhost:*,127.0.0.1:*,[::1]:*` | Accepted `Host` headers (DNS-rebinding protection). Add your hostname when exposing the API, or `*` to disable |
| `MCP_ALLOWED_ORIGINS` | `http://localhost:*,...` | Accepted browser `Origin` headers |

**Security note:** `run_sql` accepts SQL written by the client. It is limited to a single
`SELECT` in a read-only transaction, and calls to server-side functions (`pg_*`, `lo_*`,
`dblink*`, `query_to_xml`...) and the internal `app` schema are rejected. That is
defense-in-depth, not a sandbox — the app connects as the Postgres superuser by default.
Before pointing this at real data, set `DATABASE_URL` to a role with `SELECT` only on the
tables you want exposed, and set `MCP_API_KEY`.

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
  mcp_server/      MCP server: tools, SQL guard, API-key auth, stdio + HTTP entry points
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
