import asyncio
import contextlib
import logging
import uuid

import sentry_sdk
from redis.exceptions import TimeoutError as RedisTimeoutError

from app.core.config import settings
from app.core.redis import BLOCKING_POP_TIMEOUT_SECONDS
from app.db.session import SessionLocal
from app.models import Message
from app.services import chat as chat_service
from app.services import push
from app.services.presence import hub
from app.services.queue import (
    claim_translation,
    clear_translation_pending,
    finish_translation,
    reclaim_stale_translations,
    release_translation,
    take_askers,
    translating,
)
from app.services.translation.base import TranslationProvider
from app.services.translation.factory import create_provider
from app.services.translation.service import DeliveryPlan, translate_message

_ERROR_BACKOFF_SECONDS = 1

REAP_INTERVAL_SECONDS = 60

logger = logging.getLogger(__name__)


def build_provider() -> TranslationProvider | None:
    """The one provider all workers share. None means it could not be built —
    translation stays disabled, loudly, rather than the queue silently growing."""
    try:
        return create_provider()
    except Exception:
        logger.exception(
            "translation workers did NOT start: provider %r could not be created. "
            "Translation is disabled until this is fixed.",
            settings.translation_provider,
        )
        sentry_sdk.capture_exception()
        return None


async def run_translation_worker(provider: TranslationProvider | None = None) -> None:
    if provider is None:
        provider = build_provider()
        if provider is None:
            return
    logger.info("translation worker started with provider %r", settings.translation_provider)

    while True:
        message_id: uuid.UUID | None = None
        try:
            message_id = await claim_translation(BLOCKING_POP_TIMEOUT_SECONDS)
            if message_id is None:
                continue
            async with translating(message_id):
                await _handle(message_id, provider)
        except asyncio.CancelledError:
            if message_id is not None:
                with contextlib.suppress(Exception):
                    await release_translation(message_id)
            raise
        except RedisTimeoutError:
            continue
        except Exception:
            logger.exception("translation worker loop error; backing off %ss", _ERROR_BACKOFF_SECONDS)
            sentry_sdk.capture_exception()
            await asyncio.sleep(_ERROR_BACKOFF_SECONDS)
        else:
            await finish_translation(message_id)


async def reap_stale_translations() -> None:
    """Return work whose worker died without saying so — an OOM kill, a lost pod.

    The graceful path above covers a deploy; this covers everything that gets no
    chance to run code. Supervised like the other loops, so it restarts if it dies.
    """
    while True:
        await asyncio.sleep(REAP_INTERVAL_SECONDS)
        reclaimed = await reclaim_stale_translations()
        if reclaimed:
            logger.warning("reclaimed %s translation(s) abandoned by a dead worker", reclaimed)


async def _still_to_push(session, plan: DeliveryPlan) -> list[uuid.UUID]:
    """Who may still be pushed this translation, asked at the moment of pushing.

    The model takes seconds, and a push carries the text out of the app. In that time
    the sender may have deleted the message, edited it, or a reader may have hidden it
    (a block does exactly that), and the plan was drawn up before any of it. So the
    message is read again and the readers are worked out again; a plan that is not the
    first for its language (`DeliveryPlan.fresh`) pushes nobody.
    """
    if not plan.fresh:
        return []
    message = await session.get(Message, plan.message_id)
    if message is None or message.deleted_at is not None or message.edited_at != plan.edited_at:
        return []
    readers = await chat_service.readers_of(session, message)
    return [reader for reader in plan.recipient_ids if reader in readers]


async def _handle(message_id: uuid.UUID, provider: TranslationProvider) -> None:
    try:
        async with SessionLocal() as session:
            plans = await translate_message(
                session, message_id, provider, await take_askers(message_id)
            )
            await session.commit()
        async with SessionLocal() as session:
            for plan in plans:
                await hub.send_to_users(plan.recipient_ids, plan.frame())
                recipients = await _still_to_push(session, plan)
                if recipients:
                    push.notify_offline_later(
                        recipients,
                        plan.chat_id,
                        plan.sender_id,
                        push.PushContent(text=plan.translated_text)
                        if plan.translated_text
                        else None,
                    )
    finally:
        await clear_translation_pending(message_id)
