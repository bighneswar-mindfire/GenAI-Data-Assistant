import asyncio

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from mcp import Client

from app.config import settings
from app.mcp_server import mcp
from app.mcp_server.http import mount_mcp
from app.sql_agent.db import engine

EXPECTED_TOOLS = {
    "ask_assistant",
    "search_documents",
    "get_database_schema",
    "run_sql",
    "list_documents",
}

INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "pytest", "version": "0"},
    },
}
MCP_HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


def _call(tool: str, arguments: dict):
    async def run():
        async with Client(mcp) as client:
            return await client.call_tool(tool, arguments)

    return asyncio.run(run())


def _text(result) -> str:
    return " ".join(block.text for block in result.content if hasattr(block, "text"))


@pytest.fixture(scope="module")
def postgres_available():
    try:
        with engine.connect():
            return True
    except Exception:
        return False


# ---- tool surface (no external services needed) -------------------------------------------


def test_exposes_expected_tools_and_resource():
    async def run():
        async with Client(mcp) as client:
            tools = await client.list_tools()
            resources = await client.list_resources()
            return tools.tools, resources.resources

    tools, resources = asyncio.run(run())
    assert {t.name for t in tools} == EXPECTED_TOOLS
    assert [str(r.uri) for r in resources] == ["schema://database"]

    by_name = {t.name: t for t in tools}
    assert by_name["run_sql"].annotations.read_only_hint is True
    assert by_name["ask_assistant"].annotations.read_only_hint is False  # it stores chat history


def test_run_sql_rejects_non_select_before_touching_the_database():
    result = _call("run_sql", {"query": "UPDATE orders SET status = 'completed'"})
    assert result.is_error
    assert "SELECT" in _text(result)


def test_run_sql_rejects_superuser_functions():
    result = _call("run_sql", {"query": "SELECT pg_read_file('/etc/passwd')"})
    assert result.is_error
    assert "blocked" in _text(result)


def test_run_sql_rejects_internal_app_schema():
    result = _call("run_sql", {"query": "SELECT * FROM app.conversation_turns"})
    assert result.is_error
    assert "app" in _text(result)


def test_search_documents_validates_arguments():
    assert _call("search_documents", {"query": "x", "top_k": 99}).is_error
    assert _call("search_documents", {"query": ""}).is_error


def test_ask_assistant_rejects_blank_message():
    result = _call("ask_assistant", {"message": "   "})
    assert result.is_error
    assert "blank" in _text(result)


def test_infrastructure_failures_give_the_client_a_useful_message(monkeypatch):
    def boom(*args, **kwargs):
        raise ConnectionError("qdrant at http://secret-host:6333 refused")

    monkeypatch.setattr("app.mcp_server.server.search", boom)
    result = _call("search_documents", {"query": "refund policy"})
    assert result.is_error
    text = _text(result)
    assert "ConnectionError" in text and "Qdrant" in text
    assert "secret-host" not in text  # internal addresses stay in the server log


def test_list_documents_validates_pagination():
    assert _call("list_documents", {"limit": 0}).is_error
    assert _call("list_documents", {"offset": -1}).is_error


# ---- live Postgres ------------------------------------------------------------------------


def test_run_sql_returns_rows(postgres_available):
    if not postgres_available:
        pytest.skip("Postgres not reachable")
    result = _call("run_sql", {"query": "SELECT 1 AS n, 2.50::numeric AS price"})
    assert not result.is_error
    data = result.structured_content
    assert data["rows"] == [{"n": 1, "price": "2.50"}]
    assert data["truncated"] is False


def test_run_sql_caps_rows_and_flags_truncation(postgres_available):
    if not postgres_available:
        pytest.skip("Postgres not reachable")
    result = _call("run_sql", {"query": "SELECT g FROM generate_series(1, 500) AS g"})
    data = result.structured_content
    assert data["row_count"] == 200
    assert len(data["rows"]) == 200
    assert data["truncated"] is True


def test_run_sql_reports_database_errors_to_the_client(postgres_available):
    if not postgres_available:
        pytest.skip("Postgres not reachable")
    result = _call("run_sql", {"query": "SELECT * FROM no_such_table"})
    assert result.is_error
    assert "no_such_table" in _text(result)


def test_get_database_schema_lists_business_tables(postgres_available):
    if not postgres_available:
        pytest.skip("Postgres not reachable")
    schema = _text(_call("get_database_schema", {}))
    assert "customers(" in schema and "orders(" in schema
    assert "conversation_turns" not in schema  # internal app schema stays hidden


def test_list_documents_returns_envelope(postgres_available):
    if not postgres_available:
        pytest.skip("Postgres not reachable")
    data = _call("list_documents", {"limit": 5}).structured_content
    assert data["limit"] == 5 and data["offset"] == 0
    assert data["total"] >= len(data["items"])


# ---- HTTP mounting, auth and host protection ---------------------------------------------


def _mounted_client(monkeypatch, api_key: str = "", hosts: str = "testserver") -> TestClient:
    monkeypatch.setattr(settings, "mcp_api_key", api_key)
    monkeypatch.setattr(settings, "mcp_allowed_hosts", hosts)
    app = FastAPI()
    mount_mcp(app)
    return TestClient(app)


def test_http_initialize_works_without_key_when_none_configured(monkeypatch):
    with _mounted_client(monkeypatch) as client:
        response = client.post("/mcp", json=INITIALIZE, headers=MCP_HEADERS)
    assert response.status_code == 200
    assert "genai-data-assistant" in response.text


def test_http_requires_bearer_key_when_configured(monkeypatch):
    with _mounted_client(monkeypatch, api_key="s3cret") as client:
        missing = client.post("/mcp", json=INITIALIZE, headers=MCP_HEADERS)
        wrong = client.post("/mcp", json=INITIALIZE, headers={**MCP_HEADERS, "Authorization": "Bearer nope"})
        right = client.post("/mcp", json=INITIALIZE, headers={**MCP_HEADERS, "Authorization": "Bearer s3cret"})
    assert missing.status_code == 401
    assert missing.headers["www-authenticate"] == "Bearer"
    assert wrong.status_code == 401
    assert right.status_code == 200


def test_http_rejects_unexpected_host_header(monkeypatch):
    with _mounted_client(monkeypatch, hosts="localhost:*") as client:
        response = client.post("/mcp", json=INITIALIZE, headers=MCP_HEADERS)  # Host: testserver
    assert response.status_code in (400, 403, 421)


def test_mounting_does_not_change_other_routes_404_behaviour(monkeypatch):
    with _mounted_client(monkeypatch) as client:
        response = client.get("/definitely-not-a-route")
    assert response.status_code == 404
    assert response.json() == {"detail": "Not Found"}
