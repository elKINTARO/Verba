import logging
from contextlib import asynccontextmanager

import sentry_sdk

logger = logging.getLogger(__name__)


@asynccontextmanager
async def post_commit_fanout(what: str):
    """The write is already committed; telling people about it must not undo it.

    Everything inside runs after a commit, so a Redis blip has nothing left to
    roll back — it can only turn a saved change into an error the user sees, and
    stop whatever fan-out comes next. Swallow it, record it, move on.
    """
    try:
        yield
    except Exception:
        logger.exception("post-commit fan-out failed: %s", what)
        sentry_sdk.capture_exception()
