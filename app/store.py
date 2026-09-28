from sqlalchemy import text

from app.db import engine
from app.schemas.documents import DocumentInfo


def list_documents(limit: int = 20, offset: int = 0) -> tuple[list[DocumentInfo], int]:
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT id, filename, content_type, chunk_count, ingested_at FROM app.documents "
                "ORDER BY ingested_at LIMIT :limit OFFSET :offset"
            ),
            {"limit": limit, "offset": offset},
        ).mappings().all()
        total = conn.execute(text("SELECT COUNT(*) FROM app.documents")).scalar_one()
    return [DocumentInfo(**row) for row in rows], total


def document_exists(document_id: str) -> bool:
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT 1 FROM app.documents WHERE id = :id"), {"id": document_id}
        ).first()
    return row is not None


def save_document(info: DocumentInfo) -> None:
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO app.documents (id, filename, content_type, chunk_count, ingested_at)
                VALUES (:id, :filename, :content_type, :chunk_count, :ingested_at)
                """
            ),
            info.model_dump(),
        )


def delete_document(document_id: str) -> None:
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM app.documents WHERE id = :id"), {"id": document_id})
