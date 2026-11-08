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

_URL = "https://api.openai.com/v1/audio/transcriptions"
TIMEOUT_SECONDS = 90
_FILE_NAMES = {"audio/mp4": "voice.m4a", "audio/webm": "voice.webm"}
_UNREADABLE = frozenset({400, 413, 415, 422})
_ERROR_CODE = re.compile(r"[a-z_]{1,64}")


class OpenAITranscriber:
    """OpenAI's transcription endpoint over httpx, not the official package.

    Same reasoning as `TwilioSmsSender`: the SDK is one more dependency for a single form
    POST, and what matters here is exactly what ends up in an error or a log — which is
    easier to hold when nothing between us and the response writes either.

    Sends the file and the model and nothing else. No `language`: forcing one makes a
    person who speaks another get their words rendered into the wrong one. No
    `response_format`: the default answers `{text, usage}` for every model, and a model
    that can say more (the detected languages) is read for it when it does.

    ponytail: the candidate-language hint some models take is not sent. Its exact shape
    is not confirmed against a real response, and a wrong field would fail every request
    rather than one; add it after the quality measurement (plan, step 0.2).
    """

    def __init__(
        self, api_key: str, model: str, *, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        self._key = api_key
        self.model = model
        self._transport = transport

    async def transcribe(self, request: TranscriptionRequest) -> TranscriptionResult:
        file_name = _FILE_NAMES.get(request.content_type)
        if file_name is None:
            raise TranscriptionRejectedError("that kind of audio cannot be recognised")

        try:
            async with httpx.AsyncClient(
                timeout=TIMEOUT_SECONDS, transport=self._transport
            ) as client:
                response = await client.post(
                    _URL,
                    headers={"Authorization": f"Bearer {self._key}"},
                    data={"model": self.model},
                    files={"file": (file_name, request.audio, request.content_type)},
                )
        except Exception as exc:
            logger.error("speech recognition unreachable: %s", type(exc).__name__)
            raise TranscriptionUnavailableError("speech recognition is not available") from None

        if not response.is_success:
            logger.error(
                "speech recognition refused the audio: http=%s code=%s",
                response.status_code,
                _error_code(response),
            )
            if response.status_code in _UNREADABLE:
                raise TranscriptionRejectedError("that recording could not be recognised")
            raise TranscriptionUnavailableError("speech recognition is not available")

        try:
            payload = response.json()
        except ValueError:
            payload = None
        text = payload.get("text") if isinstance(payload, dict) else None
        if not isinstance(text, str):
            logger.error("speech recognition answered with something that is not a transcript")
            raise TranscriptionUnavailableError("speech recognition is not available")

        return TranscriptionResult(
            text=text,
            language=_language_code(payload.get("language")),
            audio_ms=_billed_milliseconds(payload.get("usage")),
            model=self.model,
        )


def _error_code(response: httpx.Response) -> str | None:
    """The service's own short name for what went wrong, and only if it looks like one.

    The rest of the body is not logged: an error message can quote the request, and the
    request is somebody's voice.
    """
    try:
        code = response.json()["error"]["code"]
    except Exception:
        return None
    return code if isinstance(code, str) and _ERROR_CODE.fullmatch(code) else None


def _language_code(said) -> str | None:
    """A language only in the form we use ourselves: two lowercase ASCII letters.

    Anything else — a full name like `ukrainian`, a different case — is not translated
    here; the caller recognises the language from the text, as it does for every message.
    """
    if isinstance(said, str) and len(said) == 2 and said.isascii() and said.islower():
        return said if said.isalpha() else None
    return None


def _billed_milliseconds(usage) -> int | None:
    if not isinstance(usage, dict) or usage.get("type") != "duration":
        return None
    seconds = usage.get("seconds")
    if isinstance(seconds, bool) or not isinstance(seconds, (int, float)):
        return None
    return round(seconds * 1000)
