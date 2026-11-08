import asyncio
from types import SimpleNamespace

import pytest

from app.services.translation.base import TranslationError, TranslationRequest
from app.services.translation.providers import gemini
from app.services.translation.providers.gemini import GeminiProvider


class _FakeModels:
    def __init__(self, response, calls):
        self._response = response
        self._calls = calls

    async def generate_content(self, *, model, contents, config):
        self._calls.append(SimpleNamespace(model=model, contents=contents, config=config))
        return self._response


class _FakeClient:
    def __init__(self, response):
        self.calls: list = []
        self.aio = SimpleNamespace(models=_FakeModels(response, self.calls))


def _response(text, pt=12, ct=7):
    return SimpleNamespace(
        text=text,
        usage_metadata=SimpleNamespace(prompt_token_count=pt, candidates_token_count=ct),
    )


def _provider(response):
    client = _FakeClient(response)
    return GeminiProvider(client, "flash-model", "pro-model"), client


async def test_maps_result_and_tokens():
    provider, client = _provider(_response("  Привіт  ", pt=30, ct=9))
    req = TranslationRequest(text="hi", source_lang="en", target_lang="uk", tier="cheap")

    result = await provider.translate(req)

    assert result.text == "Привіт"
    assert result.provider == "gemini"
    assert result.model == "flash-model"
    assert result.input_tokens == 30 and result.output_tokens == 9


async def test_strong_tier_selects_the_strong_model():
    provider, client = _provider(_response("x"))
    req = TranslationRequest(text="hi", source_lang="en", target_lang="uk", tier="strong")

    await provider.translate(req)

    assert client.calls[0].model == "pro-model"


async def test_prompt_parts_reach_the_sdk():
    provider, client = _provider(_response("x"))
    req = TranslationRequest(text="secret text", source_lang="en", target_lang="uk")

    await provider.translate(req)

    call = client.calls[0]
    assert "secret text" in call.contents
    assert "translator" in call.config.system_instruction

async def test_empty_response_raises_instead_of_storing_blank():
    provider, _ = _provider(_response("   "))
    req = TranslationRequest(text="hi", source_lang="en", target_lang="uk")

    with pytest.raises(TranslationError):
        await provider.translate(req)


class _HangingModels:
    async def generate_content(self, *, model, contents, config):
        await asyncio.sleep(3600)


async def test_a_hung_provider_call_is_cut_off(monkeypatch):
    monkeypatch.setattr(gemini, "_TIMEOUT_SECONDS", 0.2)
    client = SimpleNamespace(aio=SimpleNamespace(models=_HangingModels()))
    provider = GeminiProvider(client, "flash-model", "pro-model")
    req = TranslationRequest(text="hi", source_lang="en", target_lang="uk")

    with pytest.raises(TranslationError, match="timed out"):
        await provider.translate(req)


async def test_thinking_is_disabled_on_every_call():
    provider, client = _provider(_response("x"))
    await provider.translate(TranslationRequest(text="hi", source_lang="en", target_lang="uk"))

    assert client.calls[0].config.thinking_config.thinking_budget == 0


class _BoomModels:
    async def generate_content(self, *, model, contents, config):
        err = RuntimeError(f"upstream 400: bad request for contents={contents!r}")
        err.code = 400
        raise err


async def test_sdk_error_is_sanitized_and_drops_content():
    client = SimpleNamespace(aio=SimpleNamespace(models=_BoomModels()))
    provider = GeminiProvider(client, "flash-model", "pro-model")
    req = TranslationRequest(text="TOP SECRET MESSAGE", source_lang="en", target_lang="uk")

    with pytest.raises(TranslationError) as excinfo:
        await provider.translate(req)

    msg = str(excinfo.value)
    assert "TOP SECRET MESSAGE" not in msg
    assert "status=400" in msg and "RuntimeError" in msg and "model=flash-model" in msg
    assert excinfo.value.__cause__ is None
