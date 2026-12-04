-- Internal application state (document metadata, conversation history).
-- Kept in a separate schema from public so the SQL agent's schema
-- introspection (which only looks at the public schema) never sees it.
CREATE SCHEMA IF NOT EXISTS app;

CREATE TABLE app.documents (
    id TEXT PRIMARY KEY,
    filename TEXT NOT NULL,
    content_type TEXT NOT NULL,
    chunk_count INTEGER NOT NULL DEFAULT 0,
    ingested_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE app.conversation_turns (
    id BIGSERIAL PRIMARY KEY,
    session_id TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_conversation_turns_session_id ON app.conversation_turns(session_id, created_at);
