from app.core.config import settings
from app.services.transcription.base import Transcriber
from app.services.transcription.providers.gemini import GeminiTranscriber
from app.services.transcription.providers.mock import MockTranscriber
from app.services.transcription.providers.openai import OpenAITranscriber


def create_transcriber(name: str | None = None) -> Transcriber:
    """The one place a provider is chosen. Same shape as `create_object_store`.

    An empty `STT_PROVIDER` means speech recognition is switched off, and asking for a
    transcriber then is a programming error rather than a configuration one. Callers
    check first; this refuses loudly so the check cannot be forgotten silently.
    """
    provider = (settings.stt_provider if name is None else name).lower()
    if not provider:
        raise ValueError("STT_PROVIDER is empty: speech recognition is disabled")
    if provider == "mock":
        return MockTranscriber()
    if provider == "openai":
        if not settings.stt_api_key:
            raise ValueError("STT_PROVIDER=openai needs STT_API_KEY")
        return OpenAITranscriber(settings.stt_api_key, settings.stt_model)
    if provider == "gemini":
        key = settings.stt_api_key or settings.gemini_api_key
        if not key:
            raise ValueError("STT_PROVIDER=gemini needs STT_API_KEY or GEMINI_API_KEY")
        return GeminiTranscriber(key, settings.stt_model)
    raise ValueError(f"unknown transcription provider: {provider!r}")
