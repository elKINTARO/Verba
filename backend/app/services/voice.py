"""Taking the order for the words of a voice message.

Everything here is about money, as it is for documents. Recognising speech is paid for
by the minute, every reader of a message can press the button, and nothing is bought
until somebody does. The row is written before the queue hears about it, because the
row is what stops the second reader paying for the first reader's recording; and the
queue is told only after the row is committed, because a worker that claims an id it
cannot find drops the work and leaves the row waiting forever.

The words belong to the recording and not to a reader, so there is one row for
everybody. Who pressed is remembered separately, only for as long as it matters: the
worker needs to know whom to translate for when the words arrive.
"""

import uuid

import sentry_sdk
from sqlalchemy import or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import (
    NotFoundError,
    OwnVoiceError,
    ServiceBusyError,
    VoiceBudgetSpentError,
)
from app.core.redis import redis_client
from app.models import Message, MessageTranslationAsk, User, VoiceTranscript
from app.services import attachments as attachment_service
from app.services import chat as chat_service
from app.services import usage
from app.services.translation.service import reads_in_original
from app.services.queue import ask_for_translation, enqueue_transcription, enqueue_translation

WORKER_ALIVE_KEY = "voice:worker"
WORKER_ALIVE_SECONDS = 300
"""Set by the transcription worker's loop each time round, so it lapses only when no worker has run for five
minutes — longer than one call can take. The API reads it before it
sells a press: configured on the API half and not on the worker half, a press is
queued and nothing ever answers it."""

FINAL_FAILURES = ("voice_too_long", "message_gone")
"""Failures that asking again cannot mend, and would pay for again: the recording is
longer than allowed, or the message it belonged to is gone."""

_WAITERS_PREFIX = "voice:wait:"
_WAITERS_TTL_SECONDS = 15 * 60


async def add_waiter(transcript_id: uuid.UUID, user_id: uuid.UUID) -> None:
    """Remember that this reader is waiting for the words, for as long as it is worth it.

    Redis and not a table: if it is lost the reader presses again, which costs nothing
    because the words are by then recognised or still on their way. One transaction, so
    a list that is added to is never left without its expiry.
    """
    key = f"{_WAITERS_PREFIX}{transcript_id}"
    async with redis_client.pipeline(transaction=True) as pipe:
        pipe.sadd(key, str(user_id))
        pipe.expire(key, _WAITERS_TTL_SECONDS)
        await pipe.execute()


async def take_waiters(transcript_id: uuid.UUID) -> set[uuid.UUID]:
    """Everyone who pressed while the words were being recognised, once.

    Read and cleared in one transaction: between a read and a separate delete, somebody
    adding themselves would be wiped along with the list and never told.
    """
    key = f"{_WAITERS_PREFIX}{transcript_id}"
    async with redis_client.pipeline(transaction=True) as pipe:
        pipe.smembers(key)
        pipe.delete(key)
        raw, _ = await pipe.execute()
    return {uuid.UUID(value) for value in raw}


async def _forget_waiter(transcript_id: uuid.UUID, user_id: uuid.UUID) -> None:
    await redis_client.srem(f"{_WAITERS_PREFIX}{transcript_id}", str(user_id))


async def request_voice_text(
    session: AsyncSession, viewer: User, chat_id: uuid.UUID, message_id: uuid.UUID
) -> VoiceTranscript:
    """Order the words of this recording, or find them already ordered or recognised.

    Pressing twice costs once, and so does two people pressing in the same second: the
    insert carries the whole decision, the database refuses the second row, and the
    loser is told nothing was queued and waits for the same words.

    The reader is put on the waiting list *before* the status is read for the last
    time. The other order leaves a gap: read `pending`, the worker finishes and takes
    the list, and only then is the reader added — to a list nobody will ever take. This
    way a reader is either on the list the worker takes, or sees `done` and is taken off
    it again.

    Not found, in every case where the viewer should not be here — not a member, the
    message hidden or deleted, a chat that is not the message's own, a message that is
    not a recording. The existence of a recording is the thing a block must not give
    away, so a reader who hid it, or who was blocked from it, is answered exactly as a
    stranger is, and nothing is paid for them.

    The speaker is refused (409). They know what they said, and recognising it for them
    would be paying to read their own message back.

    A row that ended `failed` is the one case where pressing again should buy something,
    unless it failed for a reason a second try would repeat and pay for (`FINAL_FAILURES`),
    so it is moved back to `pending` by an update that matches only those `failed`: two people
    retrying at once still order one recognition. The day's budget is consulted only
    when this press would buy something — never for words already recognised or under
    way, which are answered even when the money is gone.
    """
    if not settings.stt_provider:
        raise ServiceBusyError("speech recognition is switched off")

    if not await redis_client.exists(WORKER_ALIVE_KEY):
        raise ServiceBusyError("speech recognition is not running, try again in a moment")

    message = await chat_service.readable_message(session, viewer.id, message_id)
    if message.chat_id != chat_id:
        raise NotFoundError("message not found")
    recording = (await attachment_service.attachments_for(session, [message.id])).get(message.id)
    if recording is None or recording.kind != "audio":
        raise NotFoundError("message not found")
    if message.sender_id == viewer.id:
        raise OwnVoiceError("you cannot ask for the words of your own voice message")

    standing = await session.scalar(
        select(VoiceTranscript.status).where(VoiceTranscript.attachment_id == recording.id)
    )
    if standing in (None, "failed"):
        await refuse_if_the_day_is_spent(session)

    claimed = await session.scalar(
        pg_insert(VoiceTranscript)
        .values(attachment_id=recording.id, status="pending")
        .on_conflict_do_nothing(index_elements=["attachment_id"])
        .returning(VoiceTranscript.id)
    )
    if claimed is None:
        claimed = await session.scalar(
            update(VoiceTranscript)
            .where(
                VoiceTranscript.attachment_id == recording.id,
                VoiceTranscript.status == "failed",
                or_(VoiceTranscript.failure.is_(None), VoiceTranscript.failure.not_in(FINAL_FAILURES)),
            )
            .values(status="pending", failure=None)
            .returning(VoiceTranscript.id)
        )
    await session.commit()

    if claimed is not None:
        await _queue_or_release(session, claimed)

    row = await session.scalar(
        select(VoiceTranscript).where(VoiceTranscript.attachment_id == recording.id)
    )
    if row is None:
        raise NotFoundError("message not found")
    await add_waiter(row.id, viewer.id)
    row = await session.scalar(
        select(VoiceTranscript)
        .where(VoiceTranscript.id == row.id)
        .execution_options(populate_existing=True)
    )
    if row is None:
        raise NotFoundError("message not found")
    if row.status != "pending":
        await _forget_waiter(row.id, viewer.id)
    if row.status == "done":
        await order_translation(session, message, {viewer.id})
    return row


async def order_translation(
    session: AsyncSession, message: Message, reader_ids: set[uuid.UUID]
) -> None:
    """Queue the translation of the words for the readers who need one.

    Only those for whom the words are in another language: a reader of the language they
    were spoken in, or one they said they understand, has everything the button promised.
    The press is remembered as an ask so the reader gets it even with translation
    switched off, which is the only way a recording is translated for anybody.
    """
    if not reader_ids:
        return
    await session.refresh(message)
    needing = set(
        await session.scalars(
            select(User.id).where(User.id.in_(reader_ids), ~reads_in_original(message.source_lang))
        )
    )
    for user_id in needing:
        await session.execute(
            pg_insert(MessageTranslationAsk)
            .values(message_id=message.id, user_id=user_id)
            .on_conflict_do_nothing(constraint="uq_message_translation_asks_msg_user")
        )
        await ask_for_translation(message.id, user_id)
    await session.commit()
    if needing:
        await enqueue_translation(message.id)


async def refuse_if_the_day_is_spent(session: AsyncSession) -> None:
    """Sentry hears about it here, once per person who presses, and not in the worker."""
    if await usage.voice_day_is_spent(session):
        sentry_sdk.capture_message("daily speech recognition budget spent")
        raise VoiceBudgetSpentError("today's speech recognition budget is spent")


async def _queue_or_release(session: AsyncSession, transcript_id: uuid.UUID) -> None:
    """Hand the work to the queue, and undo the claim if the queue will not take it.

    A `pending` row nobody is working on is worse than no row: it is what the unique
    `attachment_id` holds against every later press, so a Redis outage lasting a second
    would otherwise make that recording unrecognisable for good.
    """
    try:
        await enqueue_transcription(transcript_id)
    except Exception:
        await session.execute(
            update(VoiceTranscript)
            .where(VoiceTranscript.id == transcript_id)
            .values(status="failed")
        )
        await session.commit()
        raise ServiceBusyError("could not queue that recording, try again in a moment") from None
