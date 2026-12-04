from langchain_core.language_models.chat_models import BaseChatModel
from langchain_groq import ChatGroq
from langchain_ollama import ChatOllama, OllamaEmbeddings

from app.config import settings

REQUEST_TIMEOUT_SECONDS = 60


def get_chat_llm(temperature: float = 0) -> BaseChatModel:
    provider = settings.llm_provider.strip().lower()

    if provider == "ollama":
        return ChatOllama(
            model=settings.ollama_chat_model,
            base_url=settings.ollama_base_url,
            temperature=temperature,
            client_kwargs={"timeout": REQUEST_TIMEOUT_SECONDS},
        )

    if provider == "groq":
        if not settings.groq_api_key:
            raise ValueError("GROQ_API_KEY must be set when LLM_PROVIDER=groq")
        return ChatGroq(
            model=settings.groq_model,
            api_key=settings.groq_api_key,
            temperature=temperature,
            timeout=REQUEST_TIMEOUT_SECONDS,
            max_retries=2,
        )

    raise ValueError(f"Unknown LLM_PROVIDER '{settings.llm_provider}'. Use 'ollama' or 'groq'.")


def get_embeddings() -> OllamaEmbeddings:
    return OllamaEmbeddings(
        model=settings.ollama_embed_model,
        base_url=settings.ollama_base_url,
        client_kwargs={"timeout": REQUEST_TIMEOUT_SECONDS},
    )


def structured_output_method() -> str:
    """How with_structured_output should constrain the model, per provider.

    Groq models (e.g. gpt-oss) often answer in plain text instead of calling the forced tool,
    which Groq rejects with a 400; JSON-schema mode is reliable there. Ollama keeps the
    function-calling method it has always used.
    """
    return "json_schema" if settings.llm_provider.strip().lower() == "groq" else "function_calling"
