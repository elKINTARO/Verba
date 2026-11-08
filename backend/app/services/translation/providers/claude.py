import asyncio
import logging
import time

from app.services.translation.base import (
    TranslationError,
    TranslationRequest,
    TranslationResult,
)
from app.services.translation.prompts import build_prompt

logger = logging.getLogger(__name__)

PROVIDER_NAME = "claude"

_MAX_TOKENS = 4096
_TIMEOUT_SECONDS = 30
_SLOW_CALL_SECONDS = 5

_THINKING_OFF = {"type": "disabled"}
_THINKING_OFF_BY_MODEL = {"claude-sonnet-5-5": {"type": "between_tools"}}
"""A translation is never thought about first: thinking costs seconds out of the 5-8 s
budget. Sonnet 5.5 rejects "disabled" with a 400 and names its own off switch,
"between_tools" — with no tools in the call, that is no thinking at all."""


class ClaudeProvider:
    def __init__(self, client, model_cheap: str, model_strong: str):
        self._client = client
        self._models = {"cheap": model_cheap, "strong": model_strong}

    async def translate(self, req: TranslationRequest) -> TranslationResult:
        parts = build_prompt(req)
        model = self._models.get(req.tier, self._models["cheap"])

        started = time.monotonic()
        try:
            message = await asyncio.wait_for(
                self._client.messages.create(
                    model=model,
                    max_tokens=_MAX_TOKENS,
                    thinking=_THINKING_OFF_BY_MODEL.get(model, _THINKING_OFF),
                    system=[
                        {
                            "type": "text",
                            "text": parts.system,
                            "cache_control": {"type": "ephemeral"},
                        }
                    ],
                    messages=[{"role": "user", "content": parts.user}],
                ),
                timeout=_TIMEOUT_SECONDS,
            )
        except asyncio.TimeoutError:
            raise TranslationError(
                f"claude timed out after {_TIMEOUT_SECONDS}s (model={model})"
            ) from None
        except Exception as exc:
            status = getattr(exc, "status_code", None)
            detail = type(exc).__name__ + (f", status={status}" if status is not None else "")
            raise TranslationError(f"claude request failed (model={model}, {detail})") from None

        elapsed = time.monotonic() - started
        if elapsed > _SLOW_CALL_SECONDS:
            logger.warning(
                "slow translation: model=%s took %.1fs (budget is 5-8s end to end)",
                model,
                elapsed,
            )

        usage = message.usage
        if message.stop_reason == "refusal":
            category = getattr(getattr(message, "stop_details", None), "category", None)
            logger.warning(
                "claude refused to translate (model=%s, category=%s); "
                "delivering the original text untranslated",
                model,
                category,
            )
            return _result(req.text, model, usage)

        text = "".join(
            block.text for block in message.content if getattr(block, "type", None) == "text"
        ).strip()
        if not text:
            raise TranslationError(f"claude returned no translation (model={model})")
        return _result(text, model, usage)


def _result(text: str, model: str, usage) -> TranslationResult:
    read = getattr(usage, "cache_read_input_tokens", 0) or 0
    written = getattr(usage, "cache_creation_input_tokens", 0) or 0
    return TranslationResult(
        text=text,
        provider=PROVIDER_NAME,
        model=model,
        input_tokens=(getattr(usage, "input_tokens", 0) or 0) + read + written,
        output_tokens=getattr(usage, "output_tokens", 0) or 0,
        cache_read_tokens=read,
        cache_write_tokens=written,
    )
