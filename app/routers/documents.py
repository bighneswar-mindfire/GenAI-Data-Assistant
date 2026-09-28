from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status

from app.config import settings
from app.rag.chunking import chunk_text
from app.rag.loaders import load_text
from app.rag.vectorstore import delete_document_chunks, upsert_chunks
from app.rate_limit import rate_limit
from app.schemas.documents import DocumentInfo, DocumentListResponse
from app.store import delete_document as store_delete_document
from app.store import document_exists, list_documents, save_document

router = APIRouter(prefix="/documents", tags=["documents"])

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md"}
MAX_FILE_SIZE_BYTES = 20 * 1024 * 1024


@router.get("", response_model=DocumentListResponse)
def get_documents(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    items, total = list_documents(limit=limit, offset=offset)
    return DocumentListResponse(items=items, total=total, limit=limit, offset=offset)


@router.post("/ingest", response_model=DocumentInfo, dependencies=[Depends(rate_limit)])
async def ingest_document(file: UploadFile = File(...)):
    extension = Path(file.filename).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{extension}'. Allowed: {sorted(ALLOWED_EXTENSIONS)}",
        )

    content = await file.read()
    if len(content) > MAX_FILE_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"File exceeds the {MAX_FILE_SIZE_BYTES // (1024 * 1024)}MB limit",
        )

    documents_dir = Path(settings.documents_dir)
    documents_dir.mkdir(parents=True, exist_ok=True)

    doc_id = str(uuid4())
    dest_path = documents_dir / f"{doc_id}{extension}"
    dest_path.write_bytes(content)

    try:
        text = load_text(dest_path)
    except Exception as exc:
        dest_path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Could not read file contents: {exc}",
        ) from exc

    chunks = chunk_text(text)
    if not chunks:
        dest_path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No extractable text found in file",
        )

    try:
        upsert_chunks(document_id=doc_id, filename=file.filename, chunks=chunks)
    except Exception as exc:
        dest_path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Embedding service unavailable: {exc}",
        ) from exc

    info = DocumentInfo(
        id=doc_id,
        filename=file.filename,
        content_type=file.content_type or "application/octet-stream",
        chunk_count=len(chunks),
        ingested_at=datetime.now(timezone.utc),
    )
    save_document(info)
    return info


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(document_id: str):
    if not document_exists(document_id):
        raise HTTPException(status_code=404, detail="Document not found")

    documents_dir = Path(settings.documents_dir)
    for path in documents_dir.glob(f"{document_id}.*"):
        path.unlink()

    delete_document_chunks(document_id)
    store_delete_document(document_id)
