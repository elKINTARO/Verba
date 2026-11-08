import ast
import logging
from pathlib import Path

import httpx
import pytest

from app.core.config import settings
from app.services.transcription.base import (
    Transcriber,
    TranscriptionRejectedError,
    TranscriptionRequest,
    TranscriptionResult,
    TranscriptionUnavailableError,
)
from app.services.transcription.factory import create_transcriber
from app.services.transcription.providers.mock import MockTranscriber
from app.services.transcription.providers.openai import OpenAITranscriber

KEY = "sk-test-THE-SECRET-KEY"
AUDIO = b"\x00\x00\x00\x18ftypM4A \x00\x00\x02\x00M4A mp42" + b"\x00" * 64


def _request(content_type: str = "audio/mp4", duration_ms: int = 23_400) -> TranscriptionRequest:
    return TranscriptionRequest(audio=AUDIO, content_type=content_type, duration_ms=duration_ms)


def _transcriber(handler, model: str = "gpt-transcribe") -> OpenAITranscriber:
    return OpenAITranscriber(KEY, model, transport=httpx.MockTransport(handler))


def _answer(body, status: int = 200):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json=body)

    return handler


async def test_it_sends_the_file_and_the_model_and_nothing_that_names_a_language():
    seen: list[httpx.Request] = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={"text": "Привіт"})

    await _transcriber(handler).transcribe(_request())

    [request] = seen
    assert request.method == "POST"
    assert str(request.url) == "https://api.openai.com/v1/audio/transcriptions"
    assert request.headers["authorization"] == f"Bearer {KEY}"
    body = request.read()
    assert b'name="model"\r\n\r\ngpt-transcribe' in body
    assert b'name="file"; filename="voice.m4a"' in body
    assert b"Content-Type: audio/mp4" in body
    assert AUDIO in body
    assert b'name="language"' not in body
    assert b'name="prompt"' not in body


async def test_a_browser_recording_goes_up_under_a_name_that_says_what_it_is():
    seen: list[httpx.Request] = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={"text": "ok"})

    await _transcriber(handler).transcribe(_request("audio/webm"))

    assert b'filename="voice.webm"' in seen[0].read()


async def test_a_type_it_cannot_name_is_refused_before_anything_is_sent():
    def handler(request):
        raise AssertionError("nothing should have been sent")

    with pytest.raises(TranscriptionRejectedError):
        await _transcriber(handler).transcribe(_request("audio/ogg"))


async def test_the_text_comes_back_with_the_model_that_made_it():
    result = await _transcriber(_answer({"text": "Зустріч о чотирнадцятій"})).transcribe(_request())

    assert result == TranscriptionResult(
        text="Зустріч о чотирнадцятій", language=None, audio_ms=None, model="gpt-transcribe"
    )


async def test_a_model_billed_by_the_second_reports_how_long_the_audio_was():
    body = {"text": "ok", "usage": {"type": "duration", "seconds": 23.4}}

    result = await _transcriber(_answer(body)).transcribe(_request())

    assert result.audio_ms == 23_400


async def test_a_model_billed_by_tokens_does_not_pretend_to_know_the_length():
    body = {
        "text": "ok",
        "usage": {"type": "tokens", "input_tokens": 14, "output_tokens": 45, "total_tokens": 59},
    }

    result = await _transcriber(_answer(body)).transcribe(_request())

    assert result.audio_ms is None


@pytest.mark.parametrize(
    ("said", "kept"),
    [("uk", "uk"), ("fr", "fr"), ("ukrainian", None), ("UK", None), ("", None), (None, None), (5, None)],
)
async def test_only_a_two_letter_language_code_is_believed(said, kept):
    result = await _transcriber(_answer({"text": "ok", "language": said})).transcribe(_request())

    assert result.language == kept


async def test_silence_is_an_empty_text_not_an_error():
    result = await _transcriber(_answer({"text": ""})).transcribe(_request())

    assert result.text == ""


@pytest.mark.parametrize("status", [429, 500, 502, 503, 504])
async def test_a_busy_or_broken_service_is_worth_asking_again(status):
    with pytest.raises(TranscriptionUnavailableError):
        await _transcriber(_answer({"error": {"code": "x"}}, status)).transcribe(_request())


@pytest.mark.parametrize("status", [401, 403])
async def test_our_own_credentials_being_refused_is_ours_to_fix_not_the_files(status):
    with pytest.raises(TranscriptionUnavailableError):
        await _transcriber(_answer({"error": {"code": "invalid_api_key"}}, status)).transcribe(
            _request()
        )


@pytest.mark.parametrize("status", [400, 413, 415, 422])
async def test_a_file_the_service_will_not_read_is_not_worth_sending_again(status):
    with pytest.raises(TranscriptionRejectedError):
        await _transcriber(_answer({"error": {"code": "bad_audio"}}, status)).transcribe(
            _request()
        )


@pytest.mark.parametrize(
    "failure", [httpx.ConnectError("no route"), httpx.ReadTimeout("too slow")]
)
async def test_no_answer_at_all_is_worth_asking_again(failure):
    def handler(request):
        raise failure

    with pytest.raises(TranscriptionUnavailableError):
        await _transcriber(handler).transcribe(_request())


@pytest.mark.parametrize("body", [b"<html>gateway</html>", b"[]", b'{"nothing": 1}', b'{"text": 5}'])
async def test_an_answer_that_is_not_a_transcript_is_the_services_fault(body):
    def handler(request):
        return httpx.Response(200, content=body)

    with pytest.raises(TranscriptionUnavailableError):
        await _transcriber(handler).transcribe(_request())


async def test_neither_the_key_nor_what_the_service_said_reaches_an_error_or_a_log(caplog):
    def handler(request):
        return httpx.Response(
            400, json={"error": {"code": "bad_audio", "message": f"LEAKY {KEY} ПРИВАТНИЙ ТЕКСТ"}}
        )

    with caplog.at_level(logging.DEBUG):
        with pytest.raises(TranscriptionRejectedError) as caught:
            await _transcriber(handler).transcribe(_request())

    for place in (str(caught.value), caplog.text):
        assert KEY not in place
        assert "LEAKY" not in place
        assert "ПРИВАТНИЙ" not in place
    assert "bad_audio" in caplog.text


async def test_a_network_failure_carries_no_address_or_key(caplog):
    def handler(request):
        raise httpx.ConnectError(f"cannot reach https://api.openai.com with {KEY}")

    with caplog.at_level(logging.DEBUG):
        with pytest.raises(TranscriptionUnavailableError) as caught:
            await _transcriber(handler).transcribe(_request())

    for place in (str(caught.value), caplog.text):
        assert KEY not in place
        assert "api.openai.com" not in place
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__


def test_the_errors_are_answered_as_a_gateway_would():
    assert TranscriptionUnavailableError.status == 502
    assert TranscriptionRejectedError.status == 422
    assert TranscriptionUnavailableError.code != TranscriptionRejectedError.code


async def test_the_stand_in_hands_back_what_it_was_told_to():
    transcriber = MockTranscriber(text="Привіт, як справи?", language="uk")

    result = await transcriber.transcribe(_request(duration_ms=5_000))

    assert result == TranscriptionResult(
        text="Привіт, як справи?", language="uk", audio_ms=5_000, model="mock-1"
    )


def test_both_providers_satisfy_the_interface():
    assert isinstance(MockTranscriber(), Transcriber)
    assert isinstance(OpenAITranscriber(KEY, "gpt-transcribe"), Transcriber)


def test_the_stand_in_is_reachable_by_name():
    assert isinstance(create_transcriber("mock"), MockTranscriber)


def test_nothing_is_built_while_recognition_is_switched_off():
    with pytest.raises(ValueError, match="speech recognition is disabled"):
        create_transcriber("")


def test_a_provider_nobody_wrote_is_refused():
    with pytest.raises(ValueError, match="unknown transcription provider"):
        create_transcriber("nope")


def test_openai_names_the_key_it_is_missing(monkeypatch):
    monkeypatch.setattr(settings, "stt_api_key", "")

    with pytest.raises(ValueError, match="STT_API_KEY"):
        create_transcriber("openai")


def test_openai_is_built_from_the_settings(monkeypatch):
    monkeypatch.setattr(settings, "stt_api_key", KEY)
    monkeypatch.setattr(settings, "stt_model", "gpt-4o-transcribe")

    transcriber = create_transcriber("openai")

    assert isinstance(transcriber, OpenAITranscriber)
    assert transcriber.model == "gpt-4o-transcribe"


def test_the_recommended_model_is_the_default():
    assert type(settings).model_fields["stt_model"].default == "gpt-transcribe"


PROVIDERS = "app.services.transcription.providers"


def _reaches_for_a_provider(source: str) -> list[str]:
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ImportFrom) and node.module:
            if node.module.startswith(PROVIDERS):
                found.append(node.module)
            elif node.module == "app.services.transcription" and any(
                alias.name == "providers" for alias in node.names
            ):
                found.append("providers")
        elif isinstance(node, ast.Import):
            found += [alias.name for alias in node.names if alias.name.startswith(PROVIDERS)]
    return found


@pytest.mark.parametrize(
    "source",
    [
        "from app.services.transcription.providers.openai import OpenAITranscriber",
        "from app.services.transcription.providers import openai",
        "from app.services.transcription import providers",
        "from app.services.transcription import providers as p, base",
        "import app.services.transcription.providers.openai",
    ],
)
def test_the_scan_sees_every_way_of_reaching_a_provider(source):
    assert _reaches_for_a_provider(source)


@pytest.mark.parametrize(
    "source",
    [
        "from app.services.transcription.base import Transcriber",
        "from app.services.transcription import base, factory",
        "from app.services.transcription.factory import create_transcriber",
    ],
)
def test_the_scan_leaves_the_front_door_alone(source):
    assert _reaches_for_a_provider(source) == []


def test_no_module_outside_the_package_reaches_for_a_provider():
    app_root = Path(__file__).resolve().parents[1] / "app"
    package = app_root / "services" / "transcription"
    offenders = [
        f"{path.name}: {name}"
        for path in app_root.rglob("*.py")
        if package not in path.parents
        for name in _reaches_for_a_provider(path.read_text(encoding="utf-8"))
    ]

    assert offenders == []
