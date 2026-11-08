"""Turning one recording into words, once, and writing down what it cost.

The order of the steps is the design. The row is read in a short session, the provider
is called with none open, and the result is written in another: a call takes seconds and
a connection held across it is one out of a small pool doing nothing. Everything that can
go wrong after the provider has answered still leaves the money on the row, because the
minutes were real whether or not the words were.

Nothing here raises at the caller. A recording that cannot be read leaves a row saying
so, and the reader gets the button back.
"""

import asyncio
import contextlib
import datetime as dt
import logging
import uuid
from dataclasses import dataclass
from typing import get_args

import sentry_sdk
from redis.exceptions import TimeoutError as RedisTimeoutError
from sqlalchemy import select

from app.core.config import settings
from app.core.errors import VoiceBudgetSpentError, VoiceTooLongError
from app.core.redis import BLOCKING_POP_TIMEOUT_SECONDS, redis_client
from app.db.session import SessionLocal
from app.models import Attachment, ChatMember, Message, VoiceTranscript
from app.schemas.user import ReadingLanguage
from app.services import chat as chat_service
from app.services import usage, voice
from app.services.attachments import VOICE_MAX_MS, VOICE_TOLERANCE_MS
from app.services.presence import hub
from app.services.queue import (
    claim_transcription,
    enqueue_transcription,
    finish_transcription,
    reclaim_stale_transcriptions,
    release_transcription,
    transcribing,
    transcriptions_in_flight,
)
from app.services.storage.factory import object_store
from app.services.transcription.base import (
    Transcriber,
    TranscriptionRejectedError,
    TranscriptionRequest,
    TranscriptionUnavailableError,
)
from app.services.translation.detect import detect_language
from app.services.translation.worker import REAP_INTERVAL_SECONDS

logger = logging.getLogger(__name__)

TOTAL_SECONDS = 120
"""The whole call, upload to answer. The provider's own timeout applies to each phase
separately, and the queue's heartbeat cannot tell a worker that is waiting from one that
is stuck, so this is the only bound on how long one recording can hold the worker."""

MIN_BYTES_PER_SECOND = 2_000
"""The lowest bitrate this reckons a voice recording to have, for models that bill by
tokens and so never say how long the audio was. Sender-declared length is only their
word; the size of the file is not. A calibration knob: higher counts honest high-bitrate
files for more than they are, lower lets a very thin one be counted for less."""

SILENCE_MS = 4_000
_SILENCE_PHRASES = frozenset(
    {
        "дякую за перегляд",
        "дякуємо за перегляд",
        "спасибо за просмотр",
        "продолжение следует",
        "thanks for watching",
        "thank you for watching",
        "merci d'avoir regardé cette vidéo",
        "gracias por ver el vídeo",
        "vielen dank fürs zuschauen",
        "dziękuję za obejrzenie",
    }
)
"""What speech models write for a few seconds of nothing: the sign-off of the videos they
learned from. Compared whole and only on a short recording, so a person who really does
say it at the end of a long message keeps their words."""

FORGOTTEN_AFTER_SECONDS = 120
_ERROR_BACKOFF_SECONDS = 1
_LANGUAGES = frozenset(get_args(ReadingLanguage))


@dataclass(frozen=True)
class _Job:
    transcript_id: uuid.UUID
    attachment_id: uuid.UUID
    message_id: uuid.UUID
    chat_id: uuid.UUID
    sender_id: uuid.UUID
    storage_key: str
    content_type: str
    declared_ms: int
    fallback_language: str


def billed_ms(declared_ms: int, returned_ms: int | None, size_bytes: int) -> int:
    """How long to charge for. The provider's own figure, when it gives one, wins over
    the sender's; without it the size of the file stands in, because a sender can state
    five seconds and upload minutes."""
    if returned_ms is not None:
        return max(declared_ms, returned_ms)
    return max(declared_ms, size_bytes * 1000 // MIN_BYTES_PER_SECOND)


def _is_silence(text: str, heard_ms: int) -> bool:
    return heard_ms < SILENCE_MS and text.lower().strip(" .!?…,") in _SILENCE_PHRASES


def _working_key(transcript_id: uuid.UUID) -> str:
    return f"voice:work:{transcript_id}"


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


async def _claim_row(transcript_id: uuid.UUID) -> _Job | None:
    """Read the work. Only a `pending` row is work: a duplicate queue entry for words
    already recognised finds `done` and does nothing, instead of buying them twice.

    The lock is for two entries for the same row meeting two workers at once (a deploy
    runs the old and the new side by side): both would read `pending` and both pay. It
    expires on its own, sooner than the queue hands a dead worker's claim to another.
    """
    if not await redis_client.set(_working_key(transcript_id), "1", nx=True, ex=int(TOTAL_SECONDS) + 60):
        return None
    async with SessionLocal() as session:
        row = await session.get(VoiceTranscript, transcript_id)
        if row is None or row.status != "pending":
            return None
        attachment = (
            await session.get(Attachment, row.attachment_id) if row.attachment_id else None
        )
        message = (
            await session.get(Message, attachment.message_id)
            if attachment is not None and attachment.message_id
            else None
        )
        if message is None or message.deleted_at is not None or attachment is None:
            logger.info("the recording behind a queued transcript is gone; nothing to do")
            row.status, row.failure, row.finished_at = "failed", "message_gone", _now()
            await session.commit()
            return None
        return _Job(
            transcript_id=transcript_id,
            attachment_id=attachment.id,
            message_id=message.id,
            chat_id=message.chat_id,
            sender_id=message.sender_id,
            storage_key=attachment.storage_key,
            content_type=attachment.content_type,
            declared_ms=attachment.duration_ms or 0,
            fallback_language=message.source_lang,
        )


async def _record(
    job: _Job,
    status: str,
    *,
    failure: str | None = None,
    text: str | None = None,
    language: str | None = None,
    model: str | None = None,
    spent_ms: int = 0,
) -> bool:
    """Write down how an attempt ended. False if the message went while it ran.

    The cost is written either way, accumulated on what earlier attempts spent: a
    recognition that did not reach words is still paid for and still counts against the
    day. The words are not written for a message that is gone — its deletion cleared what
    existed then, and this would put text back behind it.

    The transcript is locked before the message, the order every deletion takes them in
    (`keys_to_erase` clears the words first and the message is touched last). The other
    way round a deletion and a finishing worker wait on each other, and the database
    ends one of them.
    """
    async with SessionLocal() as session:
        row = await session.get(
            VoiceTranscript, job.transcript_id, with_for_update={"key_share": True}
        )
        if row is None:
            return False
        message = await session.get(
            Message, job.message_id, with_for_update={"key_share": True}
        )
        alive = row.attachment_id is not None and message is not None and message.deleted_at is None
        if not alive and status in ("done", "empty"):
            status, failure, text, language = "failed", "message_gone", None, None
        row.status, row.failure, row.finished_at = status, failure, _now()
        row.text, row.language = text, language
        if model:
            row.model = model
        if spent_ms:
            row.audio_ms = (row.audio_ms or 0) + spent_ms
        if status == "done" and alive and language:
            message.source_lang = language
        await session.commit()
        return alive


async def _record_failure(job: _Job, failure: str | None, spent_ms: int = 0, model: str | None = None) -> bool:
    """Swallow a failure to write the failure down: raising here would replace a recorded
    failure with an unrecorded one."""
    try:
        return await _record(job, "failed", failure=failure, spent_ms=spent_ms, model=model)
    except Exception:
        logger.exception("could not even record that a recording failed")
        sentry_sdk.capture_exception()
        return False


async def _audience(session, message: Message) -> set[uuid.UUID]:
    """Who has this message and may be told what it says: not its speaker, not whoever
    hid it (a block does exactly that), and not whoever cleared the chat after it."""
    readers = await chat_service.readers_of(session, message)
    cleared = await session.scalars(
        select(ChatMember.user_id).where(
            ChatMember.chat_id == message.chat_id,
            ChatMember.hidden_at.is_not(None),
            ChatMember.hidden_at >= message.created_at,
        )
    )
    return readers - set(cleared) - {message.sender_id}


async def _announce(
    job: _Job,
    status: str,
    *,
    language: str | None = None,
    text: str | None = None,
    failure: str | None = None,
) -> None:
    """Tell everyone who has the message except its speaker, and never let telling undo
    what was done. Readers who hid it, or a blocker, are left out by `readers_of`."""
    try:
        async with SessionLocal() as session:
            message = await session.get(Message, job.message_id)
            if message is None or message.deleted_at is not None:
                return
            audience = await _audience(session, message)
        if not audience:
            return
        await hub.send_to_users(
            list(audience),
            {
                "type": "voice.transcription_failed" if status == "failed" else "voice.transcribed",
                "payload": {
                    "chat_id": str(job.chat_id),
                    "message_id": str(job.message_id),
                    "attachment_id": str(job.attachment_id),
                    "status": status,
                    "language": language,
                    "text": text,
                    "failure": failure,
                },
            },
        )
    except Exception:
        logger.exception("could not tell anyone about a transcription")
        sentry_sdk.capture_exception()


async def _kept(writing) -> bool:
    """Write down what the provider said, even if the worker is told to stop meanwhile.

    A deploy cancels the loop; without the shield the words and the bill are lost with
    it and the next worker pays for the same minutes again, unseen by the ceiling.
    ponytail: a cancel *during* the provider call is still not billed — the provider may
    or may not have charged; record `declared_ms` there if it shows up in the ledger.
    """
    return await asyncio.shield(writing)


async def _the_day_is_spent() -> bool:
    """Ask the ledger again, here, where the money is about to leave: the press asked
    too, but a row costs nothing until it finishes, so a burst of presses all read the
    same empty ledger."""
    async with SessionLocal() as session:
        return await usage.voice_day_is_spent(session)


async def transcribe_recording(transcript_id: uuid.UUID, transcriber: Transcriber) -> None:
    """One queued row, taken as far as it can go. Never raises for the caller."""
    job = await _claim_row(transcript_id)
    if job is None:
        return
    try:
        await _work(job, transcriber)
    finally:
        with contextlib.suppress(Exception):
            await redis_client.delete(_working_key(transcript_id))
            await voice.take_waiters(transcript_id)


async def _work(job: _Job, transcriber: Transcriber) -> None:
    if await _the_day_is_spent():
        logger.warning("a queued recording is refused: the day's budget is gone")
        await _record_failure(job, VoiceBudgetSpentError.code)
        await _announce(job, "failed", failure=VoiceBudgetSpentError.code)
        return

    try:
        audio = await object_store().get(job.storage_key)
        async with asyncio.timeout(TOTAL_SECONDS):
            result = await transcriber.transcribe(
                TranscriptionRequest(audio, job.content_type, job.declared_ms)
            )
    except Exception as broken:
        logger.exception("a recording could not be recognised")
        sentry_sdk.capture_exception()
        failure = (
            TranscriptionRejectedError.code
            if isinstance(broken, TranscriptionRejectedError)
            else TranscriptionUnavailableError.code
        )
        await _record_failure(job, failure)
        await _announce(job, "failed", failure=failure)
        return

    spent = billed_ms(job.declared_ms, result.audio_ms, len(audio))
    try:
        if result.audio_ms is not None and result.audio_ms > VOICE_MAX_MS + VOICE_TOLERANCE_MS:
            kept = await _kept(
                _record(
                    job, "failed", failure=VoiceTooLongError.code, model=result.model, spent_ms=spent
                )
            )
            if kept:
                await _announce(job, "failed", failure=VoiceTooLongError.code)
            return

        text = " ".join(result.text.split())
        heard_ms = result.audio_ms if result.audio_ms is not None else job.declared_ms
        if not text or _is_silence(text, heard_ms):
            kept = await _kept(_record(job, "empty", model=result.model, spent_ms=spent))
            if kept:
                await _announce(job, "empty")
            return

        language = (
            result.language
            if result.language in _LANGUAGES
            else await detect_language(text, fallback=job.fallback_language)
        )
        kept = await _kept(
            _record(job, "done", text=text, language=language, model=result.model, spent_ms=spent)
        )
    except Exception:
        logger.exception("could not record a recognised recording")
        sentry_sdk.capture_exception()
        await _kept(_record_failure(job, TranscriptionUnavailableError.code, spent, result.model))
        await _announce(job, "failed", failure=TranscriptionUnavailableError.code)
        return

    if kept:
        await _announce(job, "done", language=language, text=text)
        await _translate_for_waiters(job)


async def _translate_for_waiters(job: _Job) -> None:
    """Order the translation for those who pressed while the words were being made.

    After the frame, and never able to undo it: a reader who does not get a translation
    still has the words, and the button under them.
    """
    try:
        waiters = await voice.take_waiters(job.transcript_id)
        async with SessionLocal() as session:
            message = await session.get(Message, job.message_id)
            if message is None or message.deleted_at is not None:
                return
            audience = await _audience(session, message)
            await voice.order_translation(session, message, waiters & audience)
    except Exception:
        logger.exception("could not order the translation of a transcription")
        sentry_sdk.capture_exception()


async def run_transcription_worker(transcriber: Transcriber) -> None:
    """Claim recordings one at a time, forever. Another worker process is how to do more
    at once: a call is mostly waiting on somebody else's server, and the audio is held
    in memory while it runs."""
    logger.info("transcription worker started with provider %r", settings.stt_provider)
    while True:
        transcript_id: uuid.UUID | None = None
        try:
            await redis_client.set(voice.WORKER_ALIVE_KEY, "1", ex=voice.WORKER_ALIVE_SECONDS)
            transcript_id = await claim_transcription(BLOCKING_POP_TIMEOUT_SECONDS)
            if transcript_id is None:
                continue
            async with transcribing(transcript_id):
                await transcribe_recording(transcript_id, transcriber)
        except asyncio.CancelledError:
            if transcript_id is not None:
                with contextlib.suppress(Exception):
                    await release_transcription(transcript_id)
            raise
        except RedisTimeoutError:
            continue
        except Exception:
            logger.exception("transcription worker loop error; backing off %ss", _ERROR_BACKOFF_SECONDS)
            sentry_sdk.capture_exception()
            await asyncio.sleep(_ERROR_BACKOFF_SECONDS)
        else:
            await finish_transcription(transcript_id)


async def abandon(raw_id: str) -> None:
    """The queue has stopped retrying this one; let the row say so.

    A row left `pending` is what the unique `attachment_id` holds against every later
    press, so nobody could ever ask for these words again.
    """
    try:
        async with SessionLocal() as session:
            row = await session.get(VoiceTranscript, uuid.UUID(raw_id))
            if row is None or row.status != "pending":
                return
            row.status = "failed"
            row.failure = TranscriptionUnavailableError.code
            row.finished_at = _now()
            await session.commit()
    except Exception:
        logger.exception("could not release a recording the queue gave up on")
        sentry_sdk.capture_exception()


async def requeue_forgotten_transcriptions() -> int:
    """Queue again the rows that say `pending` when the queue has never heard of them.

    A death between the commit of the press and the push to the queue, or Redis losing
    its lists, leaves a row nobody works on and the unique `attachment_id` refuses a new
    one. Unlike documents these are queued again rather than failed: the press is
    seconds old and the reader is still looking at "recognising…". The worker takes only
    `pending` rows, so a recording that finishes between the two reads is not bought twice.
    """
    cutoff = _now() - dt.timedelta(seconds=FORGOTTEN_AFTER_SECONDS)
    async with SessionLocal() as session:
        waiting = list(
            await session.scalars(
                select(VoiceTranscript.id).where(
                    VoiceTranscript.status == "pending", VoiceTranscript.created_at < cutoff
                )
            )
        )
    if not waiting:
        return 0
    in_flight = await transcriptions_in_flight()
    forgotten = [row_id for row_id in waiting if str(row_id) not in in_flight]
    for row_id in forgotten:
        await enqueue_transcription(row_id)
    return len(forgotten)


async def reap_stale_transcriptions() -> None:
    """Return recordings whose worker died without saying so, and find forgotten ones."""
    while True:
        await asyncio.sleep(REAP_INTERVAL_SECONDS)
        reclaimed = await reclaim_stale_transcriptions(on_give_up=abandon)
        if reclaimed:
            logger.warning("reclaimed %s recording(s) abandoned by a dead worker", reclaimed)
        try:
            forgotten = await requeue_forgotten_transcriptions()
        except Exception:
            logger.exception("could not sweep recordings the queue has forgotten")
            sentry_sdk.capture_exception()
            continue
        if forgotten:
            logger.error("%s recording(s) were waiting on work the queue no longer had", forgotten)
