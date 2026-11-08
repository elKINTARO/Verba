"""Doing the work one press of "translate this document" asks for.

Seven steps, and the order of the last three is the whole design: read the file,
parse it, translate it, rebuild it, store the result, record the row, tell the
person. Storing before recording means a crash in between leaves bytes nobody points
at; recording before storing means a row promising a file that is not there. The
first is a fraction of a cent and is cleaned up here explicitly; the second is a
download button that answers with an error, so this takes the first and undoes it.

Nothing here raises at the caller. A document that cannot be translated leaves a row
saying so, with whatever it managed to spend on the attempt, because the money was
real whether or not the file was.
"""

import asyncio
import contextlib
import datetime as dt
import logging
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import sentry_sdk
from redis.exceptions import TimeoutError as RedisTimeoutError
from sqlalchemy import select, update

from app.core.config import settings
from app.core.errors import BudgetSpentError, DocumentTooLargeError, DocumentUnreadableError
from app.core.redis import BLOCKING_POP_TIMEOUT_SECONDS
from app.db.session import SessionLocal
from app.models import Attachment, ChatMember, DocumentTranslation, Message, User
from app.services import documents, usage
from app.services.attachments import erase_objects
from app.services.presence import hub
from app.services.queue import (
    claim_document,
    documents_in_flight,
    finish_document,
    reclaim_stale_documents,
    release_document,
    translating_document,
)
from app.services.storage.factory import object_store
from app.services.translation.base import TranslationProvider
from app.services.translation.detect import detect_language
from app.services.translation.documents import TranslatedUnits, translate_units
from app.services.translation.worker import REAP_INTERVAL_SECONDS, build_provider

logger = logging.getLogger(__name__)

_PARSERS = ThreadPoolExecutor(max_workers=2, thread_name_prefix="verba-document")

_DETECTION_SAMPLE = 2_000
_ERROR_BACKOFF_SECONDS = 1


class NothingTranslated(Exception):
    """The model answered for none of a document that had text in every paragraph.

    A paragraph nobody could translate keeps its own words, and that is deliberate: it
    turns a contract the model stumbled over in one clause into a document rather than
    a refusal. Applied to **every** paragraph, the same rule turns a complete outage
    into a quiet success — measured on eight paragraphs with the provider down: the row
    said `done`, the file was called `Договір.en.docx`, and inside it was the original,
    word for word, in the language the reader had asked to be rid of.

    Worse than the wasted minute: a `done` row is never ordered again, so that file
    could never be translated into that language for as long as it existed.

    The line is drawn where it can be defended. One paragraph out of two hundred is the
    feature. None out of two hundred is the provider being down, and the person is owed
    the word "failed" and a button that works.
    """

    def __init__(self, units: int) -> None:
        super().__init__(f"none of {units} paragraphs came back translated")


@dataclass(frozen=True)
class _Job:
    """Everything the long part needs, read before it starts and not held open.

    A translation takes minutes, and a database connection held across it is a
    connection out of a small pool doing nothing. So the row is read in one short
    session, the work happens with none, and the result is written in another.
    """

    translation_id: uuid.UUID
    attachment_id: uuid.UUID
    storage_key: str
    content_type: str
    file_name: str
    target_lang: str


async def _in_thread(work, *args):
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(_PARSERS, work, *args)


MAX_FILE_NAME = 255


def _translated_name(file_name: str, target_lang: str, extension: str) -> str:
    """`contract.docx` into English becomes `contract.en.docx`.

    The language is in the name because both files end up in the same downloads
    folder, and "contract (1).docx" is not an answer to which one is which.

    Trimmed to fit, because an uploaded name may already be the full 255 characters
    the column holds and this adds three or four more. Unchecked, that made the whole
    translation fail at the last step — after it had been paid for, and identically on
    every retry, so a file with a long name could never be translated at all.

    A leading dot is part of the name, not a separator: `.notes` is a file called
    `.notes`, and splitting on the first dot left it called nothing at all.
    """
    dot = file_name.rfind(".")
    stem = file_name[:dot] if dot > 0 else file_name
    suffix = f".{target_lang}{extension}"
    return f"{stem[: MAX_FILE_NAME - len(suffix)]}{suffix}"


async def _claim_row(session, translation_id: uuid.UUID) -> _Job | None:
    """Read the work, and put the row back into `pending` if it is a second attempt.

    Updating rather than inserting is not a style preference — see the model. The
    unique pair that stops two people paying for the same translation cannot tell a
    second press from a second attempt, so a worker that died leaves a row that only
    an update can ever move again.
    """
    row = await session.get(DocumentTranslation, translation_id)
    if row is None:
        logger.warning("a queued document translation no longer exists; nothing to do")
        return None

    attachment = (
        await session.get(Attachment, row.attachment_id) if row.attachment_id else None
    )
    if attachment is None:
        logger.warning("the file behind a queued translation is gone; giving up on it")
        row.status = "failed"
        await session.commit()
        return None

    row.status = "pending"
    await session.commit()
    return _Job(
        translation_id=translation_id,
        attachment_id=attachment.id,
        storage_key=attachment.storage_key,
        content_type=attachment.content_type,
        file_name=attachment.file_name,
        target_lang=row.target_lang,
    )


async def _produce(job: _Job, provider: TranslationProvider, spent: TranslatedUnits) -> tuple:
    """The whole expensive middle: bytes in, a stored translated file out.

    Returns (storage key, name, output format, size). `spent` is filled in as it goes
    rather than returned, so a failure halfway still leaves the caller holding the
    tokens that were paid for.
    """
    store = object_store()
    data = await store.get(job.storage_key)

    document = await _in_thread(documents.extract, job.content_type, data)
    source_lang = await detect_language(
        " ".join(unit.text for unit in document.to_translate)[:_DETECTION_SAMPLE],
        fallback=job.target_lang,
    )

    done = await translate_units(provider, document.to_translate, source_lang, job.target_lang)
    spent.model = done.model
    spent.input_tokens += done.input_tokens
    spent.output_tokens += done.output_tokens
    if document.to_translate and not done.texts:
        raise NothingTranslated(len(document.to_translate))

    rebuilt = await _in_thread(documents.rebuild, job.content_type, data, done.texts)
    shape = documents.output_format(job.content_type)
    key = f"doc/{job.translation_id}{shape.extension}"
    await store.put(key, rebuilt, shape.content_type)
    return key, _translated_name(job.file_name, job.target_lang, shape.extension), shape, len(rebuilt)


async def _record(
    translation_id: uuid.UUID,
    status: str,
    spent: TranslatedUnits,
    failure: str | None = None,
    **artefact,
) -> bool:
    """Write down how an attempt ended. False if its file was deleted meanwhile.

    The cost is written either way — it was spent. The file is not: a row whose
    document was deleted while this worker held a copy says `failed` and names nothing,
    and the caller throws away what it stored.
    """
    async with SessionLocal() as session:
        row = await session.get(DocumentTranslation, translation_id)
        if row is None:
            return False
        orphaned = row.attachment_id is None
        if orphaned:
            status, artefact = "failed", {}
        row.status = status
        row.failure = failure
        row.model = spent.model or None
        row.input_tokens = spent.input_tokens
        row.output_tokens = spent.output_tokens
        for field, value in artefact.items():
            setattr(row, field, value)
        await session.commit()
        return not orphaned


async def _audience(session, attachment_id: uuid.UUID, target_lang: str) -> list:
    """Who to tell, and where the file is — one query, because the frame needs both.

    Who: everyone in the chat who reads the language this file was translated into.
    The row records a file and a language, not a person, because the same translation
    serves all of them — which is the whole reason two presses only pay once. Telling
    only whoever pressed would leave the others watching "translating…" until they
    reloaded, since the bubble payload shows that state to every reader of the
    language, not just the one who asked.

    Where: the chat and the message. The client holds its history keyed by chat, so a
    frame naming only the file would have it searching every conversation it has open
    for somewhere to put the news.

    A message deleted for everyone while its translation was still running has no
    audience: the file is gone from the chat, and a frame about it would have the
    client looking for an attachment it no longer has. Deleted for oneself is left
    alone — every other fan-out in the app draws the line in the same place.
    """
    return list(
        await session.execute(
            select(ChatMember.user_id, Message.chat_id, Message.id.label("message_id"))
            .join(Message, Message.chat_id == ChatMember.chat_id)
            .join(Attachment, Attachment.message_id == Message.id)
            .join(User, User.id == ChatMember.user_id)
            .where(
                Attachment.id == attachment_id,
                User.reading_language == target_lang,
                Message.deleted_at.is_(None),
            )
        )
    )


async def _announce(
    job: _Job,
    translated: bool,
    file_name: str | None = None,
    content_type: str | None = None,
    failure: str | None = None,
) -> None:
    """Tell the readers, and never let telling them undo what was done.

    This is the last step and the cheapest one, and it used to be the only unguarded
    one. A blip in Redis while publishing raised out of `translate_document`, which
    meant the worker loop never marked the work finished — so the queue reclaimed it
    twenty minutes later and the whole document was translated **and paid for again**,
    with the finished file already sitting in the store and the row already saying so.

    A lost frame costs a reader a page refresh. Losing the frame is the cheaper half
    of that trade by a wide margin, so it is taken here rather than passed upwards.
    """
    try:
        async with SessionLocal() as session:
            audience = await _audience(session, job.attachment_id, job.target_lang)
        if not audience:
            return
        where = audience[0]
        await hub.send_to_users(
            [row.user_id for row in audience],
            {
                "type": "document.translated" if translated else "document.translation_failed",
                "payload": {
                    "chat_id": str(where.chat_id),
                    "message_id": str(where.message_id),
                    "attachment_id": str(job.attachment_id),
                    "target_lang": job.target_lang,
                    "file_name": file_name,
                    "content_type": content_type,
                    "failure": failure,
                },
            },
        )
    except Exception:
        logger.exception("could not tell anyone about a document translation")
        sentry_sdk.capture_exception()


async def _the_day_is_spent() -> bool:
    """Ask the ledger again, here, where the money is about to leave.

    The press asked the same question, and its answer is necessarily stale: a row costs
    nothing until it finishes, so a burst of presses all read the same empty ledger and
    all pass. This runs one document later, with the previous one's cost already
    written down, which is the only place the ceiling can mean what it says.

    One query against a table read by day, immediately before minutes of paid calls.
    """
    async with SessionLocal() as session:
        return await usage.the_day_is_spent(session)


async def _record_failure(
    translation_id: uuid.UUID, spent: TranslatedUnits, failure: str | None = None
) -> None:
    """Write the failure down, and swallow a failure to write it down.

    Reached only when something has already gone wrong. Raising here would replace a
    recorded failure with an unrecorded one, and cost the queue its acknowledgement
    on top — which is how one bad minute turns into a document translated twice.
    """
    try:
        await _record(translation_id, "failed", spent, failure=failure)
    except Exception:
        logger.exception("could not even record that a document translation failed")
        sentry_sdk.capture_exception()


async def translate_document(translation_id: uuid.UUID, provider: TranslationProvider) -> None:
    """One queued row, taken as far as it can go. Never raises for the caller."""
    async with SessionLocal() as session:
        job = await _claim_row(session, translation_id)
    if job is None:
        return

    if await _the_day_is_spent():
        logger.warning("a queued document is refused: the day's budget is gone")
        await _record_failure(translation_id, TranslatedUnits(), BudgetSpentError.code)
        await _announce(job, translated=False, failure=BudgetSpentError.code)
        return

    spent = TranslatedUnits()
    try:
        key, name, shape, size = await _produce(job, provider, spent)
    except Exception as broken:
        logger.exception("a document could not be translated into %s", job.target_lang)
        sentry_sdk.capture_exception()
        failure = (
            broken.code
            if isinstance(broken, (DocumentTooLargeError, DocumentUnreadableError))
            else None
        )
        await _record_failure(translation_id, spent, failure)
        await _announce(job, translated=False, failure=failure)
        return

    try:
        kept = await _record(
            translation_id,
            "done",
            spent,
            storage_key=key,
            file_name=name,
            content_type=shape.content_type,
            size_bytes=size,
        )
    except Exception:
        logger.exception("could not record a finished document; removing what was stored")
        sentry_sdk.capture_exception()
        await erase_objects([key])
        await _record_failure(translation_id, spent)
        await _announce(job, translated=False)
        return

    if not kept:
        # Deleted while it was being translated. The deletion erased what existed then;
        # this was written afterwards, and nothing else knows it is there.
        logger.info("a document was deleted mid-translation; discarding the result")
        await erase_objects([key])
        return

    await _announce(job, translated=True, file_name=name, content_type=shape.content_type)


async def run_document_worker(provider: TranslationProvider | None = None) -> None:
    """Claim documents one at a time, forever.

    Deliberately not concurrent within a worker. A document holds a parsed copy of
    itself in memory for as long as it is being translated, and translating is mostly
    waiting on somebody else's server — so the way to do more at once is another
    worker process, not more of them inside this one, where the memory is shared and
    the ceiling is invisible.
    """
    if provider is None:
        provider = build_provider()
        if provider is None:
            return
    logger.info("document worker started with provider %r", settings.translation_provider)

    while True:
        translation_id: uuid.UUID | None = None
        try:
            translation_id = await claim_document(BLOCKING_POP_TIMEOUT_SECONDS)
            if translation_id is None:
                continue
            async with translating_document(translation_id):
                await translate_document(translation_id, provider)
        except asyncio.CancelledError:
            if translation_id is not None:
                with contextlib.suppress(Exception):
                    await release_document(translation_id)
            raise
        except RedisTimeoutError:
            continue
        except Exception:
            logger.exception("document worker loop error; backing off %ss", _ERROR_BACKOFF_SECONDS)
            sentry_sdk.capture_exception()
            await asyncio.sleep(_ERROR_BACKOFF_SECONDS)
        else:
            await finish_document(translation_id)


async def abandon(raw_id: str) -> None:
    """The queue has stopped retrying this one; let the row say so.

    Without this the row stays `pending` for good, and `pending` is what the unique
    pair on (file, language) holds against every future press: nobody could ever ask
    for that translation again, and nothing would explain why. Marking it failed costs
    the person one more press if they want to try again, which is the whole point.

    Whatever spent tokens on the abandoned attempts is already recorded on the row by
    the worker that spent them, so an empty `TranslatedUnits` here overwrites nothing
    that matters — the status is the only thing this knows better.
    """
    try:
        async with SessionLocal() as session:
            row = await session.get(DocumentTranslation, uuid.UUID(raw_id))
            if row is None or row.status != "pending":
                return
            row.status = "failed"
            await session.commit()
    except Exception:
        logger.exception("could not release a document the queue gave up on")
        sentry_sdk.capture_exception()


FORGOTTEN_AFTER_SECONDS = 60 * 60


async def release_forgotten_documents() -> int:
    """Fail rows that say `pending` when the queue has never heard of them.

    The one failure the rest of this file cannot see. Everything that hands work back
    — a dead worker, a queue that has given up — is driven off Redis, and so is the
    record of what is in flight. If Redis loses the queue, the work is gone and the
    row is not: it says `pending` forever, the unique pair on (file, language) holds
    that against every future press, and the person watches "translating…" for the
    rest of the deployment's life. Measured, before this existed: the reaper reclaimed
    nothing and pressing the button again queued nothing.

    Chat messages have no such hole, and the reason is worth keeping in view. Their
    "in flight" marker lives in Redis too and expires, so losing Redis loses both
    halves and the reader simply gets the button back. A document's marker is a
    durable row on purpose — that is what stops two people paying for one file — and
    durability is exactly what leaves it outliving the work.

    Age alone would not do. One worker takes documents one at a time and may spend
    fifteen minutes on each, so twenty ordered at once leave the last of them waiting
    for hours, legitimately. What separates waiting from forgotten is not how long it
    has been, but whether the queue is still holding it. The hour is only a margin for
    the moment between an order being committed and reaching the queue.

    Read the rows first and the queue second, and update only rows that are still
    `pending`: a row that finished in between is left alone by the condition, and a
    row queued in between shows up in the later read. The one gap left is the
    microsecond in which reclaiming moves an id between the two lists — and a row
    wrongly failed there is picked up by the worker that still holds it anyway, which
    puts it back to `pending` and carries on.
    """
    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=FORGOTTEN_AFTER_SECONDS)
    async with SessionLocal() as session:
        waiting = list(
            await session.scalars(
                select(DocumentTranslation.id).where(
                    DocumentTranslation.status == "pending",
                    DocumentTranslation.updated_at < cutoff,
                )
            )
        )
        if not waiting:
            return 0

        in_flight = await documents_in_flight()
        forgotten = [row_id for row_id in waiting if str(row_id) not in in_flight]
        if not forgotten:
            return 0

        await session.execute(
            update(DocumentTranslation)
            .where(
                DocumentTranslation.id.in_(forgotten),
                DocumentTranslation.status == "pending",
            )
            .values(status="failed")
        )
        await session.commit()
    return len(forgotten)


async def reap_stale_documents() -> None:
    """Return documents whose worker died without saying so — an OOM kill, a lost pod."""
    while True:
        await asyncio.sleep(REAP_INTERVAL_SECONDS)
        reclaimed = await reclaim_stale_documents(on_give_up=abandon)
        if reclaimed:
            logger.warning("reclaimed %s document(s) abandoned by a dead worker", reclaimed)
        try:
            forgotten = await release_forgotten_documents()
        except Exception:
            logger.exception("could not sweep documents the queue has forgotten")
            sentry_sdk.capture_exception()
            continue
        if forgotten:
            logger.error(
                "%s document(s) were waiting on work the queue no longer had; "
                "they can be asked for again",
                forgotten,
            )
