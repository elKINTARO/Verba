"""One bot's next line in a conversation.

The bot is told it is a person texting, never that it is being tested or that its
words will be translated: a bot that knows writes "translation-friendly", and the
slang and typos we want to test disappear. It sees the other side only in
translation, exactly as a person in the app would.
"""

from dataclasses import dataclass

from app.services.translation.prompts import LANG_NAMES
from qa.calls import CallError, twice
from qa.scenarios import Persona

END = "<END>"

_TIMEOUT_SECONDS = 60
_MAX_TOKENS = 1500
_OPENING = "(The chat is empty. You write first.)"

_GENDER_LINE = {
    "male": "You are a man; use the grammatical forms a man uses about himself.",
    "female": "You are a woman; use the grammatical forms a woman uses about herself.",
}


class BotError(CallError):
    pass


@dataclass(frozen=True)
class Seen:
    """A line as this bot sees it: its own in the original, the other's translated."""

    mine: bool
    text: str


@dataclass(frozen=True)
class Turn:
    text: str | None
    done: bool
    input_tokens: int
    output_tokens: int


def system_prompt(persona: Persona, brief: str) -> str:
    lines = [
        "You are a real person chatting in a messenger app. Stay in character.",
        f"Situation: {brief}",
        f"Your goal: {persona.goal}",
        f"Write ONLY in {LANG_NAMES[persona.lang]}, whatever language the other person uses.",
        f"How you write: {persona.manner}",
        "Keep that way of writing in EVERY message, even when the talk turns serious or "
        "practical: it is who you are, not a mood.",
        "One chat message per turn. Messenger messages are short: a few sentences at "
        "most, even when you write carefully. No stage directions, no quotes, no name "
        "before the message.",
        "If you do not understand the other person, or something they said sounds odd "
        "or rude, react as a real person would: ask, wonder, or take offence.",
        f"When your goal is reached or the talk is clearly over, write your last message "
        f"and then {END} on its own line.",
    ]
    if persona.gender in _GENDER_LINE:
        lines.insert(1, _GENDER_LINE[persona.gender])
    return "\n".join(lines)


def messages(seen: list[Seen]) -> list[dict]:
    """The other side is the user, this bot is the assistant; the model needs a user turn
    first, so a bot that opens the chat is handed a note saying so."""
    turns: list[dict] = [] if seen and not seen[0].mine else [{"role": "user", "content": _OPENING}]
    for line in seen:
        turns.append({"role": "assistant" if line.mine else "user", "content": line.text})
    return turns


async def next_line(
    client, model: str, persona: Persona, brief: str, seen: list[Seen]
) -> Turn:
    """Raises BotError when the model fails twice; the conversation is then unfinished.

    An empty reply is a failure, not the end: a refusal, or thinking that used up the
    token budget, leaves no text — and read as "done" it would send a conversation cut
    short to the judge as if it had ended on its own. Only the END marker ends it.
    A reply cut off at the token limit is retried too: the judge would otherwise score
    the translation of half a sentence."""
    request = {
        "model": model,
        "max_tokens": _MAX_TOKENS,
        "output_config": {"effort": "low"},
        "system": system_prompt(persona, brief),
        "messages": messages(seen),
    }
    text, spent_in, spent_out = await twice(
        lambda: client.messages.create(**request),
        _text_of,
        timeout=_TIMEOUT_SECONDS,
        error=BotError,
    )
    done = END in text
    return Turn(
        text=text.replace(END, "").strip() or None,
        done=done,
        input_tokens=spent_in,
        output_tokens=spent_out,
    )


def _text_of(reply) -> str:
    """The reply's text, or an error if it is empty or was cut off at the token limit."""
    text = "".join(b.text for b in reply.content if getattr(b, "type", None) == "text")
    stop_reason = getattr(reply, "stop_reason", None)
    if not text.strip():
        raise BotError(f"empty reply (stop_reason={stop_reason})")
    if stop_reason == "max_tokens":
        raise BotError("reply cut off at the token limit")
    return text

