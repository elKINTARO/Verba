import pytest

from app.services.translation.base import (
    TranslationProvider,
    TranslationRequest,
    TranslationResult,
)
from app.services.translation.factory import create_provider


async def test_mock_provider_satisfies_the_contract():
    provider = create_provider("mock")
    assert isinstance(provider, TranslationProvider)

    req = TranslationRequest(text="Привіт", source_lang="uk", target_lang="fr")
    result = await provider.translate(req)

    assert isinstance(result, TranslationResult)
    assert result.text == "[fr] Привіт"
    assert result.provider == "mock"
    assert result.model
    assert result.input_tokens >= 1 and result.output_tokens >= 1
    assert result.cached is False


async def test_mock_output_is_deterministic():
    provider = create_provider("mock")
    req = TranslationRequest(text="hello", source_lang="en", target_lang="de")
    first = await provider.translate(req)
    second = await provider.translate(req)
    assert first.text == second.text == "[de] hello"


async def test_request_optional_fields_default():
    req = TranslationRequest(text="hi", source_lang="en", target_lang="pl")
    assert req.context == [] and req.style == "auto"


def test_factory_rejects_unknown_provider():
    with pytest.raises(ValueError):
        create_provider("nope")


def test_factory_claude_requires_a_key(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "anthropic_api_key", "")
    with pytest.raises(ValueError, match="ANTHROPIC_API_KEY"):
        create_provider("claude")


def test_factory_gemini_requires_a_key(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "gemini_api_key", "")
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        create_provider("gemini")
