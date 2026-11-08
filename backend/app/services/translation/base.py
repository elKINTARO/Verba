from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable


class TranslationError(Exception):
    """A provider failed to translate. The message MUST NOT carry message text or
    raw SDK error detail — it flows into logs/Sentry, which must not echo content.
    """


@dataclass
class TranslationRequest:
    text: str
    source_lang: str
    target_lang: str
    context: list[str] = field(default_factory=list)
    style: str = "auto"
    tier: str = "cheap"

    sender_gender: str | None = None
    recipient_gender: str | None = None
    """"male" or "female", or None when unknown — never anything else.

    The recipient's is set only in a direct chat: a group gets one translation per
    language for everyone, so there is no single "you" whose gender it could be.
    """

    kind: str = "message"
    """What is being translated: a chat message, or one batch of a document.

    It selects the prompt and nothing else, so a provider never learns there are two
    kinds of work — `build_prompt` reads this and every provider keeps calling that
    one function. Swapping providers stays a change inside `providers/`.
    """


@dataclass
class TranslationResult:
    text: str
    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    cached: bool = False

    cache_read_tokens: int = 0
    cache_write_tokens: int = 0


@runtime_checkable
class TranslationProvider(Protocol):
    async def translate(self, req: TranslationRequest) -> TranslationResult: ...
