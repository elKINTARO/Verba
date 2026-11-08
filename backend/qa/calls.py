"""Two attempts at a model call, with every paid token counted.

A reply that came back but could not be used — empty, cut off at the token limit,
JSON that does not parse — was still billed. Its tokens are added to the next
attempt's, and when both fail they travel on the error, so a run's budget sees all
of it. A call that never came back (timeout, network, 5xx) cost nothing to count.
"""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

_ERROR_CHARS = 300


class CallError(Exception):
    def __init__(self, message: str, input_tokens: int = 0, output_tokens: int = 0):
        super().__init__(message[:_ERROR_CHARS])
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens


async def twice[T](
    call: Callable[[], Awaitable[Any]],
    read: Callable[[Any], T],
    *,
    timeout: float,
    error: type[CallError],
) -> tuple[T, int, int]:
    """(what `read` made of the reply, input tokens, output tokens) over both attempts.

    `read` raises when the reply is unusable; that counts as a failed attempt."""
    spent_in = spent_out = 0
    for _ in range(2):
        try:
            reply = await asyncio.wait_for(call(), timeout=timeout)
        except Exception as exc:
            failure = exc
            continue
        spent_in += reply.usage.input_tokens
        spent_out += reply.usage.output_tokens
        try:
            return read(reply), spent_in, spent_out
        except Exception as exc:
            failure = exc
    raise error(f"{type(failure).__name__}: {failure}", spent_in, spent_out)
