import asyncio
import contextlib
import logging
import time
import uuid
from collections.abc import Awaitable, Callable, Iterable

import sentry_sdk

from app.core.redis import queue_redis_client, redis_client

logger = logging.getLogger(__name__)


_TAKE_IF_UNCHANGED = """
if redis.call('HGET', KEYS[1], ARGV[1]) ~= ARGV[2] then return 0 end
redis.call('HDEL', KEYS[1], ARGV[1])
return redis.call('LREM', KEYS[2], 1, ARGV[1])
"""
"""Take an id out of processing only if its start time is the one the caller read.

1 means this caller took it and may requeue it. 0 means somebody else got there first,
or the work moved on — finished, released, or claimed again with a new start time.
"""


class _Queue:
    """One queue's five operations over one set of Redis keys.

    Two kinds of work go through here — a chat message to translate, and a document
    to translate — and they differ in two numbers and nothing else. Written once
    because the interesting parts are the parts that are easy to get wrong and are
    identical: that a claim must move the work rather than remove it, that a worker
    killed mid-run must leave something to reclaim, and that work which keeps killing
    its worker has to be given up on rather than retried forever.

    A second copy of that reasoning would be a second place for it to rot.
    """

    def __init__(
        self,
        name: str,
        stale_after_seconds: int,
        abandoned_note: str,
        max_attempts: int = 3,
    ) -> None:
        self.name = name
        self.waiting = f"queue:{name}"

        self.processing = f"queue:{name}:processing"

        self.started = f"queue:{name}:started"
        self.attempts = f"queue:{name}:attempts"

        self.stale_after_seconds = stale_after_seconds

        self.max_attempts = max_attempts
        self.abandoned_note = abandoned_note

    async def enqueue(self, work_id: uuid.UUID) -> None:
        await redis_client.rpush(self.waiting, str(work_id))

    async def claim(self, timeout: int) -> uuid.UUID | None:
        """Take the next item, moving it to processing in the same atomic step.

        BLMOVE rather than BLPOP: between the two there is no instant where the id
        exists only in this worker's memory. Needs Redis 6.2+.
        """
        raw = await queue_redis_client.blmove(
            self.waiting, self.processing, timeout, "LEFT", "RIGHT"
        )
        if raw is None:
            return None
        await redis_client.hset(self.started, raw, str(time.time()))
        return uuid.UUID(raw)

    async def touch(self, work_id: uuid.UUID) -> None:
        """Say the work is still being done, so `reclaim` leaves it alone."""
        await redis_client.hset(self.started, str(work_id), str(time.time()))

    @contextlib.asynccontextmanager
    async def beating(self, work_id: uuid.UUID):
        """Keep saying it while the body runs. The claim ages only if the worker stops.

        Without this the clock starts when the work is claimed and never moves, so the
        stale window has to be longer than the longest the work can possibly take — a
        number nobody can know, set in a different file from the one that spends the
        time. The two drifted exactly as you would expect: a document may spend 15
        minutes calling the model (`documents.BUDGET_SECONDS`) and is then reclaimed at
        20, leaving five minutes for downloading, parsing, rebuilding and storing a 25
        MB file. Past that the queue hands a live worker's document to a second one, and
        the most expensive operation in the app is bought twice.

        A beat every third of the window: two may be lost to a Redis blip before
        anything is reclaimed, and a blip is logged rather than ending the heartbeat,
        because a heartbeat that gives up silently is worse than none.

        What this deliberately cannot do is notice a worker that is stuck rather than
        dead — it beats either way. The bound on that is elsewhere and already exists:
        every provider call has a timeout and a document has its own time budget, so
        the work cannot run forever, only long.
        """
        async def beat() -> None:
            while True:
                await asyncio.sleep(self.stale_after_seconds / 3)
                try:
                    await self.touch(work_id)
                except Exception:
                    logger.warning("could not refresh the claim on %s %s", self.name, work_id)

        task = asyncio.create_task(beat())
        try:
            yield
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    async def finish(self, work_id: uuid.UUID) -> None:
        """Done with it — for good, whatever the outcome."""
        raw = str(work_id)
        await redis_client.lrem(self.processing, 1, raw)
        await redis_client.hdel(self.started, raw)
        await redis_client.hdel(self.attempts, raw)

    async def release(self, work_id: uuid.UUID) -> None:
        """Hand it back at once, for a shutdown that had the courtesy to say so.

        Costs no attempt: being deployed over is not the work's fault, and waiting out
        the stale window for something we already know about would leave every
        release-time item that much later.
        """
        raw = str(work_id)
        await redis_client.lrem(self.processing, 1, raw)
        await redis_client.hdel(self.started, raw)
        await redis_client.lpush(self.waiting, raw)

    async def known(self) -> set[str]:
        """Every id this queue is holding — waiting to start, or being worked on.

        The one question that cannot be answered from the database: whether the work
        still exists. A row saying `pending` means somebody ordered it, never that
        anybody is going to do it, and the difference only shows up when Redis has
        forgotten and the row has not.
        """
        async with redis_client.pipeline(transaction=True) as pipe:
            pipe.lrange(self.waiting, 0, -1)
            pipe.lrange(self.processing, 0, -1)
            waiting, processing = await pipe.execute()
        return set(waiting) | set(processing)

    async def reclaim(
        self,
        on_requeue: Callable[[str], Awaitable[None]] | None = None,
        on_give_up: Callable[[str], Awaitable[None]] | None = None,
    ) -> int:
        """Return work whose worker never came back. The count is for the log.

        Pushed to the front: reclaimed work is older than everything queued after it,
        and whoever is waiting has already been waiting.

        Work in `processing` with no start time is adopted first: given one, now, so it
        ages like anything else. A claim is two commands — the move, then the time — and
        a Redis blip or a shutdown between them left an id that this loop, reading only
        start times, could never see. For a document that was permanent: the row stayed
        `pending`, and `release_forgotten_documents` left it alone too, because the queue
        was still holding it. `HSETNX` so a claim that is merely mid-way keeps the time
        its own worker writes a moment later.

        Only the reaper that actually takes the id out of `processing` requeues it. Two
        of them run at once whenever two worker processes do — a deploy overlaps the old
        instance with the new — and both used to read the same stale start time, both
        count an attempt and both push the id back: measured, two copies queued and two
        attempts counted for one abandoned document, which is the same translation
        bought twice and given up on after half its retries. Taking it is one atomic
        step that also checks the start time is still the one this reaper read, so work
        another reaper requeued and a worker has already claimed again is left alone —
        and so is work that finished or was released in between.
        """
        now = time.time()
        for raw in await redis_client.lrange(self.processing, 0, -1):
            await redis_client.hsetnx(self.started, raw, str(now))

        started = await redis_client.hgetall(self.started)
        reclaimed = 0
        for raw, when in started.items():
            try:
                age = now - float(when)
            except ValueError:
                age = self.stale_after_seconds + 1
            if age < self.stale_after_seconds:
                continue

            if not await redis_client.eval(_TAKE_IF_UNCHANGED, 2, self.started, self.processing, raw, when):
                continue
            attempts = await redis_client.hincrby(self.attempts, raw, 1)

            if attempts > self.max_attempts:
                await redis_client.hdel(self.attempts, raw)
                logger.error(
                    "giving up on %s %s after %s attempts; %s",
                    self.name,
                    raw,
                    attempts - 1,
                    self.abandoned_note,
                )
                sentry_sdk.capture_message(f"{self.name} abandoned after retries: {raw}")
                if on_give_up is not None:
                    await on_give_up(raw)
                continue

            if on_requeue is not None:
                await on_requeue(raw)
            await redis_client.lpush(self.waiting, raw)
            reclaimed += 1
        return reclaimed


TRANSLATIONS = _Queue(
    "translations",
    stale_after_seconds=120,
    abandoned_note="the reader can still request it by hand",
)

DOCUMENTS = _Queue(
    "documents",
    stale_after_seconds=1200,
    abandoned_note="the document keeps its original and can be asked for again",
)

TRANSCRIPTIONS = _Queue(
    "transcriptions",
    stale_after_seconds=300,
    abandoned_note="the recording keeps its sound and can be asked for again",
)
"""A call to the speech provider takes seconds and may take a minute and a half
(`providers.openai.TIMEOUT_SECONDS`), so the window sits well over three of those: with
the heartbeat the claim ages only if the worker stops, and this is how long a dead one
is waited for. Its own queue, because a chat message should not wait behind a recording
and a recording should not be reclaimed on a chat message's two minutes."""

TRANSLATION_QUEUE = TRANSLATIONS.waiting
TRANSLATION_PROCESSING = TRANSLATIONS.processing
STALE_AFTER_SECONDS = TRANSLATIONS.stale_after_seconds
MAX_ATTEMPTS = TRANSLATIONS.max_attempts

DOCUMENT_QUEUE = DOCUMENTS.waiting
DOCUMENT_PROCESSING = DOCUMENTS.processing
DOCUMENT_STALE_AFTER_SECONDS = DOCUMENTS.stale_after_seconds

TRANSCRIPTION_QUEUE = TRANSCRIPTIONS.waiting
TRANSCRIPTION_PROCESSING = TRANSCRIPTIONS.processing
TRANSCRIPTION_STALE_AFTER_SECONDS = TRANSCRIPTIONS.stale_after_seconds

_PENDING_PREFIX = "tr:pending:"
_PENDING_TTL_SECONDS = 300


def _pending_key(message_id: uuid.UUID | str) -> str:
    return f"{_PENDING_PREFIX}{message_id}"


async def enqueue_translation(message_id: uuid.UUID) -> None:
    await redis_client.set(_pending_key(message_id), "1", ex=_PENDING_TTL_SECONDS)
    await TRANSLATIONS.enqueue(message_id)


_ASKED_PREFIX = "tr:asked:"


async def ask_for_translation(message_id: uuid.UUID, user_id: uuid.UUID) -> None:
    """Remember who asked, so the worker translates for them even with their switch off.

    Kept as long as the pending marker, and read once by the job that runs next.
    ponytail: a press while the message is already being translated can miss the
    running job; the button then comes back and a second press is picked up.
    """
    key = f"{_ASKED_PREFIX}{message_id}"
    await redis_client.sadd(key, str(user_id))
    await redis_client.expire(key, _PENDING_TTL_SECONDS)


async def take_askers(message_id: uuid.UUID) -> frozenset[uuid.UUID]:
    key = f"{_ASKED_PREFIX}{message_id}"
    async with redis_client.pipeline(transaction=True) as pipe:
        pipe.smembers(key)
        pipe.delete(key)
        raw, _ = await pipe.execute()
    return frozenset(uuid.UUID(value) for value in raw)


async def claim_translation(timeout: int) -> uuid.UUID | None:
    return await TRANSLATIONS.claim(timeout)


async def finish_translation(message_id: uuid.UUID) -> None:
    await TRANSLATIONS.finish(message_id)


async def release_translation(message_id: uuid.UUID) -> None:
    await TRANSLATIONS.release(message_id)


def translating(message_id: uuid.UUID):
    """Hold the claim on this message while it is being translated."""
    return TRANSLATIONS.beating(message_id)


async def _mark_still_pending(raw: str) -> None:
    """Put the marker back so the client shows "translating…" rather than a button.

    Documents need no equivalent: their `pending` row in `document_translations` is
    the durable answer to "is one in flight", and it is still there.
    """
    await redis_client.set(_pending_key(raw), "1", ex=_PENDING_TTL_SECONDS)


async def reclaim_stale_translations() -> int:
    return await TRANSLATIONS.reclaim(on_requeue=_mark_still_pending)


async def enqueue_document(translation_id: uuid.UUID) -> None:
    """Queue one row of `document_translations` — one file into one language."""
    await DOCUMENTS.enqueue(translation_id)


async def claim_document(timeout: int) -> uuid.UUID | None:
    return await DOCUMENTS.claim(timeout)


async def finish_document(translation_id: uuid.UUID) -> None:
    await DOCUMENTS.finish(translation_id)


async def release_document(translation_id: uuid.UUID) -> None:
    await DOCUMENTS.release(translation_id)


def translating_document(translation_id: uuid.UUID):
    """Hold the claim on this document while it is being translated."""
    return DOCUMENTS.beating(translation_id)


async def reclaim_stale_documents(
    on_give_up: Callable[[str], Awaitable[None]] | None = None
) -> int:
    """Hand back documents whose worker never came back.

    `on_give_up` is how the row in the database learns that this queue has stopped
    trying. Nothing here knows what a `document_translations` row is, and it should
    not — but leaving one in `pending` forever is not a queue detail: the unique pair
    that stops two people paying twice would then stop **anyone** ever translating
    that file into that language again. The caller supplies the hand-off; see
    `documents.worker.reap_stale_documents`.
    """
    return await DOCUMENTS.reclaim(on_give_up=on_give_up)


async def documents_in_flight() -> set[str]:
    """Which document translations the queue is actually holding, as strings.

    Strings rather than uuids because that is what Redis stores, and converting a
    thousand of them to compare against a handful of rows is work for nothing.
    """
    return await DOCUMENTS.known()


async def enqueue_transcription(transcript_id: uuid.UUID) -> None:
    """Queue one row of `voice_transcripts` — one recording to be recognised."""
    await TRANSCRIPTIONS.enqueue(transcript_id)


async def claim_transcription(timeout: int) -> uuid.UUID | None:
    return await TRANSCRIPTIONS.claim(timeout)


async def finish_transcription(transcript_id: uuid.UUID) -> None:
    await TRANSCRIPTIONS.finish(transcript_id)


async def release_transcription(transcript_id: uuid.UUID) -> None:
    await TRANSCRIPTIONS.release(transcript_id)


def transcribing(transcript_id: uuid.UUID):
    """Hold the claim on this recording while it is being recognised."""
    return TRANSCRIPTIONS.beating(transcript_id)


async def reclaim_stale_transcriptions(
    on_give_up: Callable[[str], Awaitable[None]],
) -> int:
    """Hand back recordings whose worker never came back.

    `on_give_up` is how the row learns that the queue has stopped trying, and it cannot
    be left out: a row left `pending` forever would, through its unique `attachment_id`,
    stop anyone from ever asking for this recording's words again. Supplied by the worker
    (the queue does not know what a `voice_transcripts` row is).
    """
    return await TRANSCRIPTIONS.reclaim(on_give_up=on_give_up)


async def transcriptions_in_flight() -> set[str]:
    """Which recordings the queue is actually holding, as strings."""
    return await TRANSCRIPTIONS.known()


async def clear_translation_pending(message_id: uuid.UUID) -> None:
    await redis_client.delete(_pending_key(message_id))


async def is_translation_pending(message_id: uuid.UUID) -> bool:
    return await redis_client.exists(_pending_key(message_id)) == 1


async def pending_translation_ids(message_ids: Iterable[uuid.UUID]) -> set[uuid.UUID]:
    """Which of these messages have a translation in flight. One round trip."""
    ids = list(message_ids)
    if not ids:
        return set()
    values = await redis_client.mget([_pending_key(mid) for mid in ids])
    return {mid for mid, value in zip(ids, values) if value is not None}
