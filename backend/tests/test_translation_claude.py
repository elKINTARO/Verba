import asyncio
from types import SimpleNamespace

import pytest

from app.services.translation.base import TranslationError, TranslationRequest
from app.services.translation.providers import claude
from app.services.translation.providers.claude import ClaudeProvider


class _FakeMessages:
    def __init__(self, message, calls):
        self._message = message
        self._calls = calls

    async def create(self, **kwargs):
        self._calls.append(SimpleNamespace(**kwargs))
        return self._message


class _FakeClient:
    def __init__(self, message):
        self.calls: list = []
        self.messages = _FakeMessages(message, self.calls)


def _text_block(text):
    return SimpleNamespace(type="text", text=text)


def _message(blocks, stop_reason="end_turn", inp=10, out=5, read=0, written=0, details=None):
    return SimpleNamespace(
        content=blocks,
        stop_reason=stop_reason,
        stop_details=details,
        usage=SimpleNamespace(
            input_tokens=inp,
            output_tokens=out,
            cache_read_input_tokens=read,
            cache_creation_input_tokens=written,
        ),
    )


def _provider(message):
    client = _FakeClient(message)
    return ClaudeProvider(client, "haiku-model", "sonnet-model"), client


def _req(**kw):
    base = dict(text="Привіт", source_lang="uk", target_lang="en")
    base.update(kw)
    return TranslationRequest(**base)


async def test_maps_result_and_model():
    provider, _ = _provider(_message([_text_block("  Hello  ")], inp=30, out=9))

    result = await provider.translate(_req(tier="cheap"))

    assert result.text == "Hello"  # stripped
    assert result.provider == "claude"
    assert result.model == "haiku-model"
    assert result.output_tokens == 9


async def test_strong_tier_selects_the_strong_model():
    provider, client = _provider(_message([_text_block("x")]))
    await provider.translate(_req(tier="strong"))
    assert client.calls[0].model == "sonnet-model"


async def test_thinking_is_disabled_and_prefix_is_marked_cacheable():
    provider, client = _provider(_message([_text_block("x")]))
    await provider.translate(_req())

    call = client.calls[0]
    assert call.thinking == {"type": "disabled"}
    assert call.system[0]["cache_control"] == {"type": "ephemeral"}
    assert "translator" in call.system[0]["text"]
    assert "Привіт" in call.messages[0]["content"]


async def test_sonnet_5_5_is_given_the_off_switch_it_accepts():
    client = _FakeClient(_message([_text_block("x")]))
    provider = ClaudeProvider(client, "claude-haiku-4-5", "claude-sonnet-5-5")

    await provider.translate(_req(tier="strong"))
    await provider.translate(_req(tier="cheap"))

    assert client.calls[0].thinking == {"type": "between_tools"}
    assert client.calls[1].thinking == {"type": "disabled"}


async def test_input_tokens_include_cache_reads_and_writes():
    provider, _ = _provider(_message([_text_block("x")], inp=100, read=900, written=50))

    result = await provider.translate(_req())

    assert result.input_tokens == 1050


async def test_the_cache_numbers_survive_the_fold_into_the_billable_total():
    provider, _ = _provider(_message([_text_block("x")], inp=100, read=900, written=50))

    result = await provider.translate(_req())

    assert (result.cache_read_tokens, result.cache_write_tokens) == (900, 50)


async def test_a_prompt_too_short_to_cache_reports_zero_rather_than_nothing():
    provider, _ = _provider(_message([_text_block("x")], inp=340, read=0, written=0))

    result = await provider.translate(_req())

    assert result.input_tokens == 340
    assert (result.cache_read_tokens, result.cache_write_tokens) == (0, 0)


async def test_refusal_falls_back_to_the_original_text():
    refused = _message(
        [], stop_reason="refusal", details=SimpleNamespace(category="cyber", explanation="…")
    )
    provider, _ = _provider(refused)

    result = await provider.translate(_req(text="вихідний текст"))

    assert result.text == "вихідний текст"


async def test_empty_response_raises_instead_of_storing_blank():
    provider, _ = _provider(_message([]))
    with pytest.raises(TranslationError):
        await provider.translate(_req())


class _BoomMessages:
    async def create(self, **kwargs):
        err = RuntimeError(f"400 bad request for messages={kwargs['messages']!r}")
        err.status_code = 400
        raise err


async def test_sdk_error_is_sanitized_and_drops_content():
    client = SimpleNamespace(messages=_BoomMessages())
    provider = ClaudeProvider(client, "haiku-model", "sonnet-model")

    with pytest.raises(TranslationError) as excinfo:
        await provider.translate(_req(text="TOP SECRET MESSAGE"))

    msg = str(excinfo.value)
    assert "TOP SECRET MESSAGE" not in msg
    assert "status=400" in msg and "model=haiku-model" in msg
    assert excinfo.value.__cause__ is None


class _HangingMessages:
    async def create(self, **kwargs):
        await asyncio.sleep(3600)


async def test_a_hung_call_is_cut_off(monkeypatch):
    monkeypatch.setattr(claude, "_TIMEOUT_SECONDS", 0.2)
    client = SimpleNamespace(messages=_HangingMessages())
    provider = ClaudeProvider(client, "haiku-model", "sonnet-model")

    with pytest.raises(TranslationError, match="timed out"):
        await provider.translate(_req())
