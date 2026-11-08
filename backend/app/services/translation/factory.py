from app.core.config import settings
from app.services.translation.base import TranslationProvider
from app.services.translation.providers.mock import MockProvider


def create_provider(name: str | None = None) -> TranslationProvider:
    provider = (name or settings.translation_provider).lower()
    if provider == "mock":
        return MockProvider()
    if provider == "gemini":
        if not settings.gemini_api_key:
            raise ValueError("GEMINI_API_KEY is required for the gemini provider")
        from google import genai

        from app.services.translation.providers.gemini import GeminiProvider

        client = genai.Client(api_key=settings.gemini_api_key)
        return GeminiProvider(client, settings.gemini_model_cheap, settings.gemini_model_strong)
    if provider == "claude":
        if not settings.anthropic_api_key:
            raise ValueError("ANTHROPIC_API_KEY is required for the claude provider")
        import anthropic

        from app.services.translation.providers.claude import ClaudeProvider

        client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
        return ClaudeProvider(
            client, settings.claude_model_cheap, settings.claude_model_strong
        )
    raise ValueError(f"unknown translation provider: {provider!r}")
