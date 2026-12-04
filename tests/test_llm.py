import pytest
from langchain_groq import ChatGroq
from langchain_ollama import ChatOllama

from app.config import settings
from app.llm import get_chat_llm, structured_output_method


def test_ollama_provider_builds_local_client(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "ollama")
    assert isinstance(get_chat_llm(), ChatOllama)


def test_groq_provider_builds_groq_client(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "test-key")
    monkeypatch.setattr(settings, "groq_model", "some-model")
    llm = get_chat_llm(temperature=0.2)
    assert isinstance(llm, ChatGroq)
    assert llm.model_name == "some-model"
    assert llm.temperature == 0.2


def test_provider_name_is_case_insensitive(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", " Groq ")
    monkeypatch.setattr(settings, "groq_api_key", "test-key")
    assert isinstance(get_chat_llm(), ChatGroq)


def test_groq_without_api_key_fails_with_clear_message(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "")
    with pytest.raises(ValueError, match="GROQ_API_KEY"):
        get_chat_llm()


def test_unknown_provider_is_rejected(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "skynet")
    with pytest.raises(ValueError, match="LLM_PROVIDER"):
        get_chat_llm()


def test_structured_output_method_depends_on_provider(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "ollama")
    assert structured_output_method() == "function_calling"
    monkeypatch.setattr(settings, "llm_provider", "groq")
    assert structured_output_method() == "json_schema"
