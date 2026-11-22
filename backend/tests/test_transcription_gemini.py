import base64
import json
import logging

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
from app.services.transcription.providers.gemini import GeminiTranscriber

KEY = "AIza-test-THE-SECRET-KEY"
MODEL = "gemini-3.5-transcribe"
AUDIO = b"\x00\x00\x00\x18ftypM4A \x00\x00\x02\x00M4A mp42" + b"\x00" * 64


def _request(content_type: str = "audio/mp4", audio: bytes = AUDIO) -> TranscriptionRequest:
    return TranscriptionRequest(audio=audio, content_type=content_type, duration_ms=23_400)


def _transcriber(handler, model: str = MODEL) -> GeminiTranscriber:
    return GeminiTranscriber(KEY, model, transport=httpx.MockTransport(handler))


def _said(text: str) -> dict:
    return {"candidates": [{"content": {"parts": [{"text": text}], "role": "model"}, "finishReason": "STOP"}]}


def _answer(body, status: int = 200):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json=body)

    return handler


def _error(status: int, name: str, reason: str | None = None) -> dict:
    error = {"code": status, "message": f"LEAKY {KEY} ПРИВАТНИЙ ТЕКСТ", "status": name}
    if reason:
        error["details"] = [{"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": reason}]
    return {"error": error}


async def test_it_sends_the_audio_inline_with_the_key_in_a_header_and_no_language():
    seen: list[httpx.Request] = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json=_said("Привіт"))

    await _transcriber(handler).transcribe(_request())

    [request] = seen
    assert request.method == "POST"
    assert str(request.url) == (
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-transcribe:generateContent"
    )
    assert request.headers["x-goog-api-key"] == KEY
    assert KEY not in str(request.url)
    body = json.loads(request.read())
    audio, instruction = body["contents"][0]["parts"]
    assert audio["inline_data"]["mime_type"] == "audio/mp4"
    assert base64.b64decode(audio["inline_data"]["data"]) == AUDIO
    assert "Output only the transcript" in instruction["text"]
    assert body["generationConfig"] == {"temperature": 0}


async def test_a_browser_recording_goes_up_under_its_own_type():
    seen: list[httpx.Request] = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json=_said("ok"))

    await _transcriber(handler).transcribe(_request("audio/webm"))

    part = json.loads(seen[0].read())["contents"][0]["parts"][0]
    assert part["inline_data"]["mime_type"] == "audio/webm"


@pytest.mark.parametrize("content_type", ["audio/ogg", "video/mp4", "text/plain"])
async def test_a_type_it_was_never_meant_to_take_is_refused_before_anything_is_sent(content_type):
    def handler(request):
        raise AssertionError("nothing should have been sent")

    with pytest.raises(TranscriptionRejectedError):
        await _transcriber(handler).transcribe(_request(content_type))


async def test_a_file_too_large_to_travel_inline_is_refused_before_the_upload():
    def handler(request):
        raise AssertionError("nothing should have been sent")

    with pytest.raises(TranscriptionRejectedError):
        await _transcriber(handler).transcribe(_request(audio=b"\x00" * (14 * 1024 * 1024 + 1)))


async def test_the_text_comes_back_with_the_model_that_made_it_and_no_pretence_of_more():
    result = await _transcriber(_answer(_said("Зустріч о чотирнадцятій"))).transcribe(_request())

    assert result == TranscriptionResult(
        text="Зустріч о чотирнадцятій", language=None, audio_ms=None, model=MODEL
    )


def _with_usage(details) -> dict:
    body = _said("ok")
    body["usageMetadata"] = {"promptTokenCount": 166, "promptTokensDetails": details}
    return body


async def test_the_length_of_the_audio_is_worked_out_from_the_audio_tokens_alone():
    # 144 tokens of audio and 22 of instruction: a 5.76 s recording, at 25 tokens a second.
    body = _with_usage([{"modality": "AUDIO", "tokenCount": 144}, {"modality": "TEXT", "tokenCount": 22}])

    result = await _transcriber(_answer(body)).transcribe(_request())

    assert result.audio_ms == 5_760


@pytest.mark.parametrize(
    "details",
    [
        [],
        None,
        "nope",
        [{"modality": "TEXT", "tokenCount": 22}],
        [{"modality": "AUDIO"}],
        [{"modality": "AUDIO", "tokenCount": 0}],
        [{"modality": "AUDIO", "tokenCount": -5}],
        [{"modality": "AUDIO", "tokenCount": "144"}],
        [{"modality": "AUDIO", "tokenCount": True}],
        ["AUDIO"],
    ],
)
async def test_no_usable_count_leaves_the_length_unknown_rather_than_guessed(details):
    result = await _transcriber(_answer(_with_usage(details))).transcribe(_request())

    assert result.audio_ms is None


async def test_an_answer_with_no_usage_at_all_leaves_the_length_unknown():
    assert (await _transcriber(_answer(_said("ok"))).transcribe(_request())).audio_ms is None


async def test_the_pieces_of_an_answer_are_put_back_together_and_thoughts_are_left_out():
    body = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {"text": "private reasoning", "thought": True},
                        {"text": "Добрий "},
                        {"text": "день"},
                    ]
                },
                "finishReason": "STOP",
            }
        ]
    }

    result = await _transcriber(_answer(body)).transcribe(_request())

    assert result.text == "Добрий день"


async def test_silence_arrives_as_a_candidate_with_no_parts_and_is_an_empty_text():
    body = {"candidates": [{"content": {"role": "model"}, "finishReason": "STOP"}]}

    result = await _transcriber(_answer(body)).transcribe(_request())

    assert result.text == ""


async def test_an_explicitly_empty_text_is_silence_too():
    assert (await _transcriber(_answer(_said(""))).transcribe(_request())).text == ""


@pytest.mark.parametrize("status", [429, 500, 502, 503, 504])
async def test_a_busy_or_broken_service_is_worth_asking_again(status):
    with pytest.raises(TranscriptionUnavailableError):
        await _transcriber(_answer(_error(status, "RESOURCE_EXHAUSTED"), status)).transcribe(
            _request()
        )


@pytest.mark.parametrize(
    ("status", "name"), [(401, "UNAUTHENTICATED"), (403, "PERMISSION_DENIED"), (404, "NOT_FOUND")]
)
async def test_our_own_credentials_or_model_being_refused_is_ours_to_fix_not_the_files(status, name):
    with pytest.raises(TranscriptionUnavailableError):
        await _transcriber(_answer(_error(status, name), status)).transcribe(_request())


async def test_a_rejected_key_is_not_mistaken_for_a_rejected_recording():
    # Google answers a bad key with 400 INVALID_ARGUMENT, the status it uses for bad audio.
    body = _error(400, "INVALID_ARGUMENT", "API_KEY_INVALID")

    with pytest.raises(TranscriptionUnavailableError):
        await _transcriber(_answer(body, 400)).transcribe(_request())


@pytest.mark.parametrize("reason", [None, "BAD_AUDIO"])
async def test_audio_the_service_calls_an_invalid_argument_is_not_worth_sending_again(reason):
    with pytest.raises(TranscriptionRejectedError):
        await _transcriber(_answer(_error(400, "INVALID_ARGUMENT", reason), 400)).transcribe(
            _request()
        )


@pytest.mark.parametrize("status", [413, 415, 422])
async def test_the_other_statuses_for_a_file_it_will_not_read(status):
    with pytest.raises(TranscriptionRejectedError):
        await _transcriber(_answer(_error(status, "X"), status)).transcribe(_request())


async def test_a_bad_request_that_is_not_about_the_argument_is_ours_to_fix():
    # Billing, region: nothing about the recording, so a second try after the fix works.
    with pytest.raises(TranscriptionUnavailableError):
        await _transcriber(_answer(_error(400, "FAILED_PRECONDITION"), 400)).transcribe(_request())


async def test_a_bad_request_with_no_explanation_is_not_blamed_on_the_file():
    with pytest.raises(TranscriptionUnavailableError):
        await _transcriber(_answer({"unexpected": True}, 400)).transcribe(_request())


@pytest.mark.parametrize(
    "failure", [httpx.ConnectError("no route"), httpx.ReadTimeout("too slow")]
)
async def test_no_answer_at_all_is_worth_asking_again(failure):
    def handler(request):
        raise failure

    with pytest.raises(TranscriptionUnavailableError):
        await _transcriber(handler).transcribe(_request())


@pytest.mark.parametrize(
    "body",
    [
        b"<html>gateway</html>",
        b"[]",
        b'{"nothing": 1}',
        b'{"candidates": []}',
        b'{"candidates": ["x"]}',
        b'{"candidates": [{}]}',
        b'{"candidates": [{"finishReason": "MAX_TOKENS"}]}',
    ],
)
async def test_an_answer_that_is_not_a_transcript_is_the_services_fault(body):
    def handler(request):
        return httpx.Response(200, content=body)

    with pytest.raises(TranscriptionUnavailableError):
        await _transcriber(handler).transcribe(_request())


@pytest.mark.parametrize(
    "body",
    [
        {"promptFeedback": {"blockReason": "PROHIBITED_CONTENT"}},
        {"candidates": [{"finishReason": "SAFETY"}]},
        {"candidates": [{"content": {"role": "model"}, "finishReason": "PROHIBITED_CONTENT"}]},
    ],
)
async def test_audio_the_service_refuses_on_its_own_grounds_is_refused_again_not_retried(body):
    with pytest.raises(TranscriptionRejectedError):
        await _transcriber(_answer(body)).transcribe(_request())


async def test_neither_the_key_nor_what_the_service_said_reaches_an_error_or_a_log(caplog):
    body = _error(400, "INVALID_ARGUMENT", "BAD_AUDIO")

    with caplog.at_level(logging.DEBUG):
        with pytest.raises(TranscriptionRejectedError) as caught:
            await _transcriber(_answer(body, 400)).transcribe(_request())

    for place in (str(caught.value), caplog.text):
        assert KEY not in place
        assert "LEAKY" not in place
        assert "ПРИВАТНИЙ" not in place
    assert "INVALID_ARGUMENT" in caplog.text
    assert "BAD_AUDIO" in caplog.text


async def test_a_message_that_is_not_a_name_is_not_logged_as_one(caplog):
    body = {"error": {"code": 500, "status": "oops, here is the voice: ПРИВАТНИЙ", "details": []}}

    with caplog.at_level(logging.DEBUG):
        with pytest.raises(TranscriptionUnavailableError):
            await _transcriber(_answer(body, 500)).transcribe(_request())

    assert "ПРИВАТНИЙ" not in caplog.text


async def test_a_network_failure_carries_no_address_or_key(caplog):
    def handler(request):
        raise httpx.ConnectError(f"cannot reach generativelanguage.googleapis.com with {KEY}")

    with caplog.at_level(logging.DEBUG):
        with pytest.raises(TranscriptionUnavailableError) as caught:
            await _transcriber(handler).transcribe(_request())

    for place in (str(caught.value), caplog.text):
        assert KEY not in place
        assert "googleapis" not in place
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__


@pytest.mark.parametrize("model", ["", "gemini/../../x", "gemini 3", "g" * 65, "gemini?key=1"])
def test_a_model_name_that_could_change_the_address_is_refused(model):
    with pytest.raises(ValueError, match="STT_MODEL"):
        GeminiTranscriber(KEY, model)


def test_it_satisfies_the_interface():
    assert isinstance(GeminiTranscriber(KEY, MODEL), Transcriber)


def test_gemini_is_built_from_the_speech_key_when_there_is_one(monkeypatch):
    monkeypatch.setattr(settings, "stt_api_key", KEY)
    monkeypatch.setattr(settings, "gemini_api_key", "the-translation-key")
    monkeypatch.setattr(settings, "stt_model", MODEL)

    transcriber = create_transcriber("gemini")

    assert isinstance(transcriber, GeminiTranscriber)
    assert transcriber.model == MODEL
    assert transcriber._key == KEY


def test_gemini_falls_back_on_the_translation_key(monkeypatch):
    monkeypatch.setattr(settings, "stt_api_key", "")
    monkeypatch.setattr(settings, "gemini_api_key", "the-translation-key")
    monkeypatch.setattr(settings, "stt_model", MODEL)

    assert create_transcriber("gemini")._key == "the-translation-key"


def test_gemini_names_the_keys_it_is_missing(monkeypatch):
    monkeypatch.setattr(settings, "stt_api_key", "")
    monkeypatch.setattr(settings, "gemini_api_key", "")

    with pytest.raises(ValueError, match="STT_API_KEY or GEMINI_API_KEY"):
        create_transcriber("gemini")
