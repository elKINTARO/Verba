import asyncio
import logging
from collections.abc import Awaitable, Callable

import sentry_sdk

logger = logging.getLogger(__name__)

_RESTART_DELAY_SECONDS = 5.0


async def supervise(
    name: str,
    factory: Callable[[], Awaitable[None]],
    restart_delay: float = _RESTART_DELAY_SECONDS,
) -> None:
    """Run `factory()` forever, restarting it if it crashes or returns.

    `factory` is called anew each time, so a task holding a resource (the pub/sub
    subscriber, for example) gets a fresh one instead of retrying a closed handle.
    Cancellation propagates untouched so shutdown still works.
    """
    while True:
        try:
            await factory()
            logger.error("background task %r exited on its own; restarting", name)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("background task %r crashed; restarting in %ss", name, restart_delay)
            sentry_sdk.capture_exception()
        await asyncio.sleep(restart_delay)
