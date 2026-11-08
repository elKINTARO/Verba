"""One live conversation: a bot writes, the app's translation path translates, the
other bot reads the translation and answers. Every line is recorded as it happened.

The steps copy what the app does to a message on its way: the language is detected
with the sender's own as the fallback, a message detected as the reader's language
is not translated at all, and the request is built and run by the same functions
the chat uses — with the cache off, so a re-run always reaches the model.
"""

import time
from typing import Literal

from pydantic import BaseModel

from app.services.translation.base import TranslationProvider
from app.services.translation.detect import detect_language
from app.services.translation.service import (
    CONTEXT_MESSAGES,
    _is_target_language,
    build_request,
    context_line,
    translate_request,
)
from qa.bot import BotError, Seen, next_line
from qa.scenarios import Setup

MAX_LINES = 20
MIN_LINES_BEFORE_END = 8


class Line(BaseModel):
    side: Literal["a", "b"]
    original: str
    source_lang: str
    target_lang: str
    translation: str | None = None
    same_language: bool = False
    """Detected as the reader's own language, so the app would not translate it."""
    untranslated: bool = False
    """The app's fallback: the model twice answered in the wrong language, and the
    reader was handed the original. Asked the way the app asks it — an answer equal to
    the original is not enough, since "👍🔥" or "OK" rightly translate to themselves."""
    translation_error: str | None = None
    tier: str | None = None
    model: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    elapsed_ms: float = 0
    bot_input_tokens: int = 0
    bot_output_tokens: int = 0

    def as_read(self) -> str:
        """What the other side saw: the translation, or the original when there was none."""
        return self.translation if self.translation is not None else self.original


class Conversation(BaseModel):
    setup: Setup
    lines: list[Line] = []
    ended_by: Literal["end", "cap", "bot_error", "crashed"] = "cap"
    """"crashed": something no handler expected broke this conversation; the run went on."""
    error: str | None = None
    """Why the bot gave up, as the API said it. A run where every conversation stops
    here — a model that rejects a parameter, say — must say why, not just how many."""
    failed_bot_input_tokens: int = 0
    failed_bot_output_tokens: int = 0
    """Paid for bot replies that never became a line: both attempts failed."""

    @property
    def finished(self) -> bool:
        return self.ended_by not in ("bot_error", "crashed")


async def run_conversation(
    setup: Setup, bot_client, bot_model: str, provider: TranslationProvider
) -> Conversation:
    """Never raises for a failed translation: that is a finding, recorded on the line.
    A bot that fails twice leaves the conversation unfinished instead."""
    conversation = Conversation(setup=setup)
    lines = conversation.lines
    side: Literal["a", "b"] = setup.starts

    while len(lines) < MAX_LINES:
        me, them = (setup.a, setup.b) if side == "a" else (setup.b, setup.a)
        seen = [
            Seen(mine=True, text=line.original)
            if line.side == side
            else Seen(mine=False, text=line.as_read())
            for line in lines
        ]
        try:
            turn = await next_line(bot_client, bot_model, me, setup.brief, seen)
        except BotError as exc:
            conversation.ended_by = "bot_error"
            conversation.error = str(exc)
            conversation.failed_bot_input_tokens = exc.input_tokens
            conversation.failed_bot_output_tokens = exc.output_tokens
            return conversation

        if turn.text is None:
            conversation.ended_by = "end"
            return conversation

        line = await translate_line(
            provider,
            side=side,
            text=turn.text,
            sender=me,
            reader=them,
            context=context_for(lines, side),
        )
        line.bot_input_tokens = turn.input_tokens
        line.bot_output_tokens = turn.output_tokens
        lines.append(line)

        if turn.done and len(lines) >= MIN_LINES_BEFORE_END:
            conversation.ended_by = "end"
            return conversation
        side = "b" if side == "a" else "a"

    return conversation


def context_for(lines: list[Line], side: str) -> list[str]:
    """What the chat gives the model before a line: the last messages, with the author's
    own showing the translation their reader was given."""
    return [
        context_line(
            mine=earlier.side == side,
            original=earlier.original,
            as_read=earlier.translation if earlier.side == side else None,
        )
        for earlier in lines[-CONTEXT_MESSAGES:]
    ]


async def translate_line(provider, *, side, text, sender, reader, context) -> Line:
    source_lang = await detect_language(text, fallback=sender.lang)
    line = Line(side=side, original=text, source_lang=source_lang, target_lang=reader.lang)
    if source_lang == reader.lang:
        line.same_language = True
        return line

    req = build_request(
        text=text,
        source_lang=source_lang,
        target_lang=reader.lang,
        style=sender.style,
        context=context,
        sender_gender=sender.gender,
        recipient_gender=reader.gender,
    )
    line.tier = req.tier
    started = time.monotonic()
    try:
        result = await translate_request(provider, req, use_cache=False)
    except Exception as exc:
        line.translation_error = type(exc).__name__
    else:
        line.translation = result.text
        line.untranslated = result.text == text and not await _is_target_language(text, req)
        line.model = result.model
        line.input_tokens = result.input_tokens
        line.output_tokens = result.output_tokens
    line.elapsed_ms = (time.monotonic() - started) * 1000
    return line
