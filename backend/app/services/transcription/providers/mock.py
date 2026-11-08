from app.services.transcription.base import TranscriptionRequest, TranscriptionResult

MODEL_NAME = "mock-1"


class MockTranscriber:
    """Answers with what it was told to, for tests and for a machine with no key."""

    def __init__(
        self, text: str = "Це розшифровка голосового повідомлення.", language: str | None = None
    ) -> None:
        self._text = text
        self._language = language

    async def transcribe(self, request: TranscriptionRequest) -> TranscriptionResult:
        return TranscriptionResult(
            text=self._text,
            language=self._language,
            audio_ms=request.duration_ms,
            model=MODEL_NAME,
        )
