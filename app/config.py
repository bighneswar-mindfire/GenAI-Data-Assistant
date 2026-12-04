from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    database_url: str = "postgresql+psycopg2://postgres:postgres@localhost:5432/genai_assistant"
    qdrant_url: str = "http://localhost:6333"
    ollama_base_url: str = "http://localhost:11434"
    ollama_chat_model: str = "llama3.2"
    ollama_embed_model: str = "nomic-embed-text"

    # Chat model provider: "ollama" (local) or "groq" (hosted API). Embeddings always use Ollama for now.
    llm_provider: str = "ollama"
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    documents_dir: str = "data/documents"
    cors_origins: str = "*"

    # MCP server (mounted at /mcp; also runnable over stdio via `python -m app.mcp_server`)
    mcp_enabled: bool = True
    mcp_api_key: str = ""  # empty = no auth on /mcp (a startup warning is logged)
    mcp_allowed_hosts: str = "localhost:*,127.0.0.1:*,[::1]:*"
    mcp_allowed_origins: str = "http://localhost:*,http://127.0.0.1:*,http://[::1]:*"

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def mcp_allowed_hosts_list(self) -> list[str]:
        return [h.strip() for h in self.mcp_allowed_hosts.split(",") if h.strip()]

    @property
    def mcp_allowed_origins_list(self) -> list[str]:
        return [o.strip() for o in self.mcp_allowed_origins.split(",") if o.strip()]


settings = Settings()
