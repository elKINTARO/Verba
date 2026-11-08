from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from app.core.errors import AppError


class TranscriptionUnavailableError(AppError):
    """The service could not be asked, or would not answer — worth asking again.

    502, not 500: the request was fine and an upstream we depend on was not. Providers
    raise this instead of letting the HTTP client's own exception escape, because those
    carry the request URL into the central handler and from there into Sentry. Our own
    credentials being refused land here too: the recording is not at fault and the next
    attempt, after somebody fixes the key, will work.
    """

    status = 502
    code = "transcription_unavailable"


class TranscriptionRejectedError(AppError):
    """The service looked at this audio and would not read it — asking again is pointless.

    A recording that cannot be decoded, is too large for the service, or is of a kind it
    does not take. Kept apart from `TranscriptionUnavailableError` so a retry loop does
    not spend its attempts, and the money, on a file that will fail the same way.
    """

    status = 422
    code = "transcription_rejected"


@dataclass(frozen=True)
class TranscriptionRequest:
    audio: bytes
    content_type: str
    duration_ms: int
    """The length the sender stated, not a measured one. Providers do not use it to
    recognise anything; it is here for the stand-in and for whoever reckons the cost."""


@dataclass(frozen=True)
class TranscriptionResult:
    text: str
    """Empty when nobody said anything. Silence is an answer, not a failure."""

    language: str | None
    """A two-letter code, only when the provider said one in that form; otherwise None
    and the caller works it out from the text."""

    audio_ms: int | None
    """How long the provider says the audio was, when it bills by the second and tells
    us. None when it bills by tokens and does not."""

    model: str


@runtime_checkable
class Transcriber(Protocol):
    async def transcribe(self, request: TranscriptionRequest) -> TranscriptionResult: ...
