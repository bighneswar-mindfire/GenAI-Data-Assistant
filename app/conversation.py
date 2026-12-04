from sqlalchemy import text

from app.db import engine

MAX_HISTORY_TURNS = 6


def get_history(session_id: str) -> list[dict]:
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                """
                SELECT role, content FROM (
                    SELECT role, content, created_at, id
                    FROM app.conversation_turns
                    WHERE session_id = :session_id
                    ORDER BY created_at DESC, id DESC
                    LIMIT :limit
                ) recent
                ORDER BY created_at ASC, id ASC
                """
            ),
            {"session_id": session_id, "limit": MAX_HISTORY_TURNS * 2},
        ).mappings().all()
    return [{"role": row["role"], "content": row["content"]} for row in rows]


def append_turn(session_id: str, role: str, content: str) -> None:
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO app.conversation_turns (session_id, role, content) "
                "VALUES (:session_id, :role, :content)"
            ),
            {"session_id": session_id, "role": role, "content": content},
        )
