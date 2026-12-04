from sqlalchemy import text

from app.sql_agent.db import engine


STATEMENT_TIMEOUT_MS = 10_000


def execute_select(sql: str, max_rows: int | None = None) -> list[dict]:
    """Run a validated SELECT in a read-only transaction.

    If max_rows is given, at most max_rows + 1 rows are fetched so callers can tell
    whether the result was truncated without pulling the whole result set into memory.
    """
    with engine.connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text(f"SET LOCAL statement_timeout = {STATEMENT_TIMEOUT_MS}"))
        result = conn.execute(text(sql))
        columns = result.keys()
        rows = result.fetchall() if max_rows is None else result.fetchmany(max_rows + 1)
        return [dict(zip(columns, row)) for row in rows]
