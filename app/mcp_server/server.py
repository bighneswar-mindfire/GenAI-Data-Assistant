import json
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated, Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field, ValidationError
from sqlalchemy.exc import SQLAlchemyError

from app.chat_service import run_chat
from app.mcp_server.sql_guard import validate_client_sql
from app.rag.vectorstore import search
from app.schemas.chat import ChatRequest
from app.sql_agent.db import get_schema_description
from app.sql_agent.executor import execute_select
from app.store import list_documents as store_list_documents

logger = logging.getLogger("app.mcp")

MAX_SQL_ROWS = 200

INSTRUCTIONS = """\
Private data backend: company policy documents (vector search) and a Postgres business \
database (customers, products, orders).

- To answer a question about policies/documents, call search_documents and answer from the \
returned chunks, citing the filename.
- To answer a question about business data, read get_database_schema, then write a single \
read-only SELECT and call run_sql. Results are capped at 200 rows; aggregate in SQL.
- ask_assistant runs the server's own small local LLM pipeline end to end. Prefer the \
primitives above when you can reason better yourself; use ask_assistant for a quick \
self-contained answer or to continue a server-side conversation via session_id.
"""

_READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)

mcp = MCPServer(name="genai-data-assistant", instructions=INSTRUCTIONS)


@contextmanager
def _tool_errors(action: str) -> Iterator[None]:
    """Turn failures into ToolError so the client sees a useful message.

    In MCP SDK v2 only ToolError reaches the model verbatim; any other exception is treated as
    a crash and the client sees just "Error executing tool X". Bad input is reported as-is;
    infrastructure failures get a generic hint (full traceback stays in the server log).
    """
    try:
        yield
    except ToolError:
        raise
    except ValidationError as exc:
        raise ToolError("; ".join(err["msg"] for err in exc.errors())) from exc
    except ValueError as exc:
        raise ToolError(str(exc)) from exc
    except Exception as exc:
        logger.exception("MCP tool failed: %s", action)
        raise ToolError(
            f"{action} failed ({type(exc).__name__}). "
            "Check that Postgres, Qdrant and Ollama are running."
        ) from exc


def _jsonable(value: Any) -> Any:
    # Decimal / date / datetime values from Postgres -> strings, same as the SQL agent does.
    return json.loads(json.dumps(value, default=str))


@mcp.tool(
    annotations=ToolAnnotations(
        readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False
    )
)
def ask_assistant(
    message: Annotated[str, Field(description="The question to ask (max 2000 characters)")],
    session_id: Annotated[
        str | None,
        Field(description="Reuse a session_id from a previous reply to keep conversation memory"),
    ] = None,
) -> dict[str, Any]:
    """Ask the assistant's full pipeline (routes to document search, SQL, or both).

    Runs on a small local model, so answers can be imprecise for compound questions. Stores the
    exchange in server-side chat history under the returned session_id.
    """
    logger.info("tool=ask_assistant session_id=%s", session_id)
    with _tool_errors("ask_assistant"):
        response = run_chat(ChatRequest(message=message, session_id=session_id))
    return response.model_dump()


@mcp.tool(annotations=_READ_ONLY)
def search_documents(
    query: Annotated[str, Field(min_length=1, max_length=2000)],
    top_k: Annotated[int, Field(ge=1, le=20, description="Number of chunks to return")] = 4,
) -> dict[str, Any]:
    """Semantic search over the ingested policy documents.

    Returns the raw matching text chunks with filename and similarity score (higher is closer;
    scores below ~0.5 are usually irrelevant). No LLM summarisation is applied.
    """
    logger.info("tool=search_documents top_k=%d", top_k)
    with _tool_errors("Document search"):
        hits = search(query, top_k=top_k)
    return {"count": len(hits), "results": _jsonable(hits)}


@mcp.tool(annotations=_READ_ONLY)
def get_database_schema() -> str:
    """Tables, columns and CHECK constraints of the business database (public schema)."""
    with _tool_errors("Schema lookup"):
        return get_schema_description()


@mcp.tool(annotations=_READ_ONLY)
def run_sql(
    query: Annotated[
        str,
        Field(
            min_length=1,
            max_length=5000,
            description="A single PostgreSQL SELECT (or WITH ... SELECT) statement",
        ),
    ],
) -> dict[str, Any]:
    """Run one read-only SELECT against the business database and return the rows.

    Read-only transaction, 10s timeout, at most 200 rows (`truncated` is true if more matched).
    Call get_database_schema first. Numeric and date values are returned as strings.
    """
    with _tool_errors("run_sql"):
        sql = validate_client_sql(query)
        logger.info("tool=run_sql sql=%r", sql)
        try:
            rows = execute_select(sql, max_rows=MAX_SQL_ROWS)
        except SQLAlchemyError as exc:
            # Surface the database's own message so the client can fix its query.
            raise ToolError(f"SQL error: {getattr(exc, 'orig', None) or exc}") from exc

    truncated = len(rows) > MAX_SQL_ROWS
    rows = rows[:MAX_SQL_ROWS]
    return {"sql": sql, "row_count": len(rows), "truncated": truncated, "rows": _jsonable(rows)}


@mcp.tool(annotations=_READ_ONLY)
def list_documents(
    limit: Annotated[int, Field(ge=1, le=100)] = 20,
    offset: Annotated[int, Field(ge=0)] = 0,
) -> dict[str, Any]:
    """List ingested documents (id, filename, content type, chunk count, ingest time)."""
    with _tool_errors("Listing documents"):
        items, total = store_list_documents(limit=limit, offset=offset)
    return {
        "items": [item.model_dump(mode="json") for item in items],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@mcp.resource("schema://database", mime_type="text/plain", name="database-schema")
def database_schema_resource() -> str:
    """Live schema of the business database."""
    return get_schema_description()
