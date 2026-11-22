import base64
import logging
import re

import httpx

from app.services.transcription.base import (
    TranscriptionRejectedError,
    TranscriptionRequest,
    TranscriptionResult,
    TranscriptionUnavailableError,
)

logger = logging.getLogger(__name__)

_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
TIMEOUT_SECONDS = 90
_ACCEPTED_TYPES = frozenset({"audio/mp4", "audio/webm"})
_MODEL_NAME = re.compile(r"[A-Za-z0-9._-]{1,64}")
_ERROR_NAME = re.compile(r"[A-Z_]{1,64}")

_MAX_INLINE_BYTES = 14 * 1024 * 1024
"""The audio travels inside the request, base64-encoded (a third larger), and the API
refuses a request over 20 MB. A voice message is minutes of speech, nowhere near this;
the check only turns a file that could never be sent into a refusal made here, before the
upload, instead of one made by the service after it."""

_SAFETY_STOPS = frozenset({"SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII"})

_PROMPT = (
    "Transcribe this voice message exactly as spoken, in the language spoken. "
    "Output only the transcript, nothing else."
)
"""No language is named: forcing one renders the words of a person who speaks another in
the wrong one, the same reason `OpenAITranscriber` sends none."""


class GeminiTranscriber:
    """Gemini's `generateContent` over httpx, not the official package.

    The same reasoning as `OpenAITranscriber`: one POST, and what ends up in an error or
    a log is easier to hold when nothing between us and the response writes either. The
    key goes in a header, never the address, so it cannot reach a log through a URL.

    Meant for a model that only transcribes (`gemini-3.5-transcribe`). Measured against
    general-purpose Gemini models on silence and room noise, it alone answers with
    nothing; the others write words that nobody said ("00:00", "[white noise]").

    Two things in the answer are not what the first read of the API suggests. Silence
    comes back as a candidate with no `parts` at all, not with an empty one; and the
    length of the audio is never stated, only counted in tokens (see `_audio_ms`). The
    language is not stated either; the worker recognises it from the text.
    """

    def __init__(
        self, api_key: str, model: str, *, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        if not _MODEL_NAME.fullmatch(model):
            raise ValueError("STT_MODEL is not a Gemini model name")
        self._key = api_key
        self.model = model
        self._transport = transport

    async def transcribe(self, request: TranscriptionRequest) -> TranscriptionResult:
        if request.content_type not in _ACCEPTED_TYPES:
            raise TranscriptionRejectedError("that kind of audio cannot be recognised")
        if len(request.audio) > _MAX_INLINE_BYTES:
            raise TranscriptionRejectedError("that recording is too large to be recognised")

        body = {
            "contents": [
                {
                    "parts": [
                        {
                            "inline_data": {
                                "mime_type": request.content_type,
                                "data": base64.b64encode(request.audio).decode("ascii"),
                            }
                        },
                        {"text": _PROMPT},
                    ]
                }
            ],
            "generationConfig": {"temperature": 0},
        }
        try:
            async with httpx.AsyncClient(
                timeout=TIMEOUT_SECONDS, transport=self._transport
            ) as client:
                response = await client.post(
                    _URL.format(model=self.model),
                    headers={"x-goog-api-key": self._key},
                    json=body,
                )
        except Exception as exc:
            logger.error("speech recognition unreachable: %s", type(exc).__name__)
            raise TranscriptionUnavailableError("speech recognition is not available") from None

        if not response.is_success:
            status, reason = _error_names(response)
            logger.error(
                "speech recognition refused the audio: http=%s status=%s reason=%s",
                response.status_code,
                status,
                reason,
            )
            if _is_the_files_fault(response.status_code, status, reason):
                raise TranscriptionRejectedError("that recording could not be recognised")
            raise TranscriptionUnavailableError("speech recognition is not available")

        try:
            payload = response.json()
        except ValueError:
            payload = None
        text = _words(payload)
        if text is None:
            logger.error("speech recognition answered with something that is not a transcript")
            raise TranscriptionUnavailableError("speech recognition is not available")

        return TranscriptionResult(
            text=text, language=None, audio_ms=_audio_ms(payload), model=self.model
        )


_MS_PER_AUDIO_TOKEN = 40
"""Gemini counts audio at 25 tokens a second. Measured, not documented for this model:
144 tokens for a 5.76 s recording, 593 for 23.7 s, and the same for m4a and webm."""


def _audio_ms(payload) -> int | None:
    """How long the audio was, worked out from the audio tokens the service counted.

    It does not say in seconds, only in tokens, and without this the worker has the size
    of the file to go on: a recording with a high bitrate then looks several times longer
    than it was, in the usage screen and against the day's ceiling alike. None when the
    answer carries no count, which leaves the worker where it was.
    """
    usage = payload.get("usageMetadata")
    details = usage.get("promptTokensDetails") if isinstance(usage, dict) else None
    if not isinstance(details, list):
        return None
    counted = [
        detail["tokenCount"]
        for detail in details
        if isinstance(detail, dict)
        and detail.get("modality") == "AUDIO"
        and isinstance(detail.get("tokenCount"), int)
        and not isinstance(detail["tokenCount"], bool)
        and detail["tokenCount"] > 0
    ]
    return sum(counted) * _MS_PER_AUDIO_TOKEN if counted else None


def _is_the_files_fault(http_status: int, status: str | None, reason: str | None) -> bool:
    """Whether asking again with this audio is pointless.

    Google answers a rejected API key with 400 `INVALID_ARGUMENT`, the very status it
    uses for audio it cannot read. The two are told apart by the reason it attaches:
    a key is ours to fix and the next recording, after the fix, will work. Anything
    else it does not call a bad argument (billing, location, a model that is gone) is
    ours too.
    """
    if http_status in (413, 415, 422):
        return True
    return (
        http_status == 400
        and status == "INVALID_ARGUMENT"
        and not (reason or "").startswith("API_KEY")
    )


def _error_names(response: httpx.Response) -> tuple[str | None, str | None]:
    """The service's own short names for what went wrong — `RESOURCE_EXHAUSTED`,
    `API_KEY_INVALID` — and only if they look like names.

    The message is not logged: it can quote the request, and the request is somebody's
    voice.
    """
    try:
        error = response.json()["error"]
        status = error.get("status")
        reasons = [
            detail["reason"]
            for detail in error.get("details") or []
            if isinstance(detail, dict) and isinstance(detail.get("reason"), str)
        ]
    except Exception:
        return None, None
    reason = reasons[0] if reasons else None
    return _name(status), _name(reason)


def _name(value) -> str | None:
    return value if isinstance(value, str) and _ERROR_NAME.fullmatch(value) else None


def _words(payload) -> str | None:
    """The transcript, "" for silence, None when the answer is not shaped like one.

    A recording the service refuses to read on its own grounds (a safety stop, a blocked
    prompt) is refused here as well: it will be refused again.
    """
    if not isinstance(payload, dict):
        return None
    feedback = payload.get("promptFeedback")
    if isinstance(feedback, dict) and feedback.get("blockReason"):
        logger.error("speech recognition blocked the audio: %s", _name(feedback["blockReason"]))
        raise TranscriptionRejectedError("that recording could not be recognised")

    candidates = payload.get("candidates")
    if not isinstance(candidates, list) or not candidates or not isinstance(candidates[0], dict):
        return None
    candidate = candidates[0]

    content = candidate.get("content")
    parts = content.get("parts") if isinstance(content, dict) else None
    texts = [
        part["text"]
        for part in parts or []
        if isinstance(part, dict) and isinstance(part.get("text"), str) and not part.get("thought")
    ]
    if texts:
        return "".join(texts)

    finish = candidate.get("finishReason")
    if finish in _SAFETY_STOPS:
        logger.error("speech recognition stopped on the audio: %s", _name(finish))
        raise TranscriptionRejectedError("that recording could not be recognised")
    return "" if finish == "STOP" else None
