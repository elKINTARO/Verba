import asyncio
import logging
import time

from google.genai import types

from app.services.translation.base import (
    TranslationError,
    TranslationRequest,
    TranslationResult,
)
from app.services.translation.prompts import build_prompt

logger = logging.getLogger(__name__)

PROVIDER_NAME = "gemini"

_TEMPERATURE = 0.3
_TIMEOUT_SECONDS = 30
_SLOW_CALL_SECONDS = 5


class GeminiProvider:
    def __init__(self, client, model_cheap: str, model_strong: str):
        self._client = client
        self._models = {"cheap": model_cheap, "strong": model_strong}

    async def translate(self, req: TranslationRequest) -> TranslationResult:
        parts = build_prompt(req)
        model = self._models.get(req.tier, self._models["cheap"])
        started = time.monotonic()
        try:
            response = await asyncio.wait_for(
                self._client.aio.models.generate_content(
                    model=model,
                    contents=parts.user,
                    config=types.GenerateContentConfig(
                        system_instruction=parts.system,
                        temperature=_TEMPERATURE,
                        thinking_config=types.ThinkingConfig(thinking_budget=0),
                    ),
                ),
                timeout=_TIMEOUT_SECONDS,
            )
        except asyncio.TimeoutError:
            raise TranslationError(
                f"gemini timed out after {_TIMEOUT_SECONDS}s (model={model})"
            ) from None
        except Exception as exc:
            code = getattr(exc, "code", None)
            detail = type(exc).__name__ + (f", status={code}" if code is not None else "")
            raise TranslationError(f"gemini request failed (model={model}, {detail})") from None

        elapsed = time.monotonic() - started
        if elapsed > _SLOW_CALL_SECONDS:
            logger.warning(
                "slow translation: model=%s took %.1fs (budget is 5-8s end to end)",
                model,
                elapsed,
            )
        text = (response.text or "").strip()
        if not text:
            raise TranslationError("gemini returned no translation")
        usage = response.usage_metadata
        return TranslationResult(
            text=text,
            provider=PROVIDER_NAME,
            model=model,
            input_tokens=getattr(usage, "prompt_token_count", 0) or 0,
            output_tokens=getattr(usage, "candidates_token_count", 0) or 0,
        )
