"""Extra SQL checks for queries written by an MCP *client* (as opposed to our own LLM).

`validate_select_only` already enforces a single read-only SELECT. Because the app's DB
user is a Postgres superuser, a bare SELECT can still call server-side functions such as
`pg_read_file` or `lo_export`, and can read the internal `app` schema (chat history,
document metadata). This module blocks those. It is defense in depth, not a sandbox: the
robust fix is pointing DATABASE_URL at a role that only has SELECT on the business tables.
"""

import re

from app.sql_agent.validate import validate_select_only

# Token prefixes: pg_read_file, pg_ls_dir, pg_sleep, pg_catalog, lo_import, lo_export, dblink_exec ...
_BLOCKED_PREFIXES = ("pg_", "lo_", "dblink")
_BLOCKED_SUFFIXES = ("_to_xml", "_to_xmlschema")  # query_to_xml('...') can run arbitrary SQL text
_BLOCKED_TOKENS = {"set_config", "xmlquery", "xmltable"}
_APP_SCHEMA = re.compile(r'(?<![\w$])"?app"?\s*\.', re.IGNORECASE)


def validate_client_sql(sql: str) -> str:
    cleaned = validate_select_only(sql)

    tokens = set(re.findall(r"[a-zA-Z_]+", cleaned.lower()))
    for token in sorted(tokens):
        if (
            token.startswith(_BLOCKED_PREFIXES)
            or token.endswith(_BLOCKED_SUFFIXES)
            or token in _BLOCKED_TOKENS
        ):
            raise ValueError(f"Query uses a blocked function or catalog: {token}")

    if _APP_SCHEMA.search(cleaned):
        raise ValueError("Access to the internal 'app' schema is not allowed")

    return cleaned
