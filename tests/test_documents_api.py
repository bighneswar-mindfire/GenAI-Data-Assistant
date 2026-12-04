import io


def test_list_documents_returns_paginated_envelope(client):
    response = client.get("/documents")
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body["items"], list)
    assert body["limit"] == 20
    assert body["offset"] == 0
    assert body["total"] >= len(body["items"])


def test_list_documents_rejects_invalid_pagination_params(client):
    assert client.get("/documents", params={"limit": 0}).status_code == 422
    assert client.get("/documents", params={"limit": 101}).status_code == 422
    assert client.get("/documents", params={"offset": -1}).status_code == 422


def test_list_documents_respects_limit(client):
    response = client.get("/documents", params={"limit": 1, "offset": 0})
    assert response.status_code == 200
    body = response.json()
    assert len(body["items"]) <= 1
    assert body["limit"] == 1


def test_ingest_rejects_unsupported_extension(client):
    response = client.post(
        "/documents/ingest",
        files={"file": ("malware.exe", io.BytesIO(b"not a real file"), "application/octet-stream")},
    )
    assert response.status_code == 400


def test_ingest_rejects_empty_file(client):
    response = client.post(
        "/documents/ingest",
        files={"file": ("empty.txt", io.BytesIO(b""), "text/plain")},
    )
    assert response.status_code == 400


def test_ingest_rejects_oversized_file(client):
    oversized = io.BytesIO(b"x" * (21 * 1024 * 1024))
    response = client.post(
        "/documents/ingest",
        files={"file": ("big.txt", oversized, "text/plain")},
    )
    assert response.status_code == 413


def test_delete_nonexistent_document_returns_404(client):
    response = client.delete("/documents/does-not-exist")
    assert response.status_code == 404
