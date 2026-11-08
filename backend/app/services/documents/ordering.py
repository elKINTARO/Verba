"""The two ends of a document translation: taking the order, and handing back the file.

Most of this exists because of the money. The language is the reader's own, taken from
their account and never from the request, so nobody can order a translation into a
language on somebody else's behalf. The row is written before the queue hears about
it, because the row is what stops the second person paying for the first person's
file. And the queue is told only after the row is committed, because a worker that
claims an id it cannot find drops the work and leaves the row waiting forever.

Both ends ask the same question about who is allowed in, and they ask it of the same
function: a translation is the file it came from, in other words, and there is no
sense in which somebody could be allowed one and not the other.
"""

import uuid

import sentry_sdk
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import (
    BadRequestError,
    BudgetSpentError,
    DocumentFailedError,
    DocumentNotReadyError,
    NotFoundError,
    ServiceBusyError,
)
from app.models import DocumentTranslation, User
from app.services import documents, usage
from app.services.attachments import (
    SIGNED_URL_SECONDS,
    content_disposition,
    visible_file,
)
from app.services.queue import enqueue_document
from app.services.storage.base import ObjectStore

_LOCK = "uq_document_translations_attachment_lang"


async def request_translation(
    session: AsyncSession, viewer: User, attachment_id: uuid.UUID
) -> DocumentTranslation:
    """Order this file in the caller's own language, or find the order already placed.

    Pressing the button twice costs once, and so does two people pressing it in the
    same second. The insert carries the whole decision: the database refuses the
    second row, the loser is told nothing was queued, and both wait for the same file.
    Reading first and then writing would leave exactly the gap the second press fits
    into, which in a group chat with a fresh contract in it is not a rare accident.

    A row that ended `failed` is the one case where pressing again should cost
    something, so it is moved back to `pending` — by an update that matches only
    `failed`, so two people retrying at once still order one translation.

    A file nobody has sent yet is refused rather than translated. It would work, but
    the deletion path that removes an abandoned upload knows nothing about translated
    copies of it, and the bytes would outlive everything pointing at them.

    The day's budget is only consulted when this press would actually buy something —
    a translation nobody has ordered, or one that failed and is being tried again.
    Pressing on work already under way, or already finished, costs nothing and is
    answered even when the company has spent its budget for the day: refusing to say
    "it is ready" because the budget is gone would be an odd kind of thrift.
    """
    found = await visible_file(session, viewer.id, attachment_id)
    if found is None:
        raise NotFoundError("attachment not found")
    if found.message_id is None:
        raise BadRequestError("that file has not been sent yet")
    documents.refuse_if_untranslatable(found.content_type)

    target_lang = viewer.reading_language
    standing = await session.scalar(
        select(DocumentTranslation.status).where(
            DocumentTranslation.attachment_id == attachment_id,
            DocumentTranslation.target_lang == target_lang,
        )
    )
    if standing in (None, "failed"):
        await refuse_if_the_day_is_spent(session)

    claimed = await session.scalar(
        pg_insert(DocumentTranslation)
        .values(attachment_id=attachment_id, target_lang=target_lang, status="pending")
        .on_conflict_do_nothing(constraint=_LOCK)
        .returning(DocumentTranslation.id)
    )
    if claimed is None:
        claimed = await session.scalar(
            update(DocumentTranslation)
            .where(
                DocumentTranslation.attachment_id == attachment_id,
                DocumentTranslation.target_lang == target_lang,
                DocumentTranslation.status == "failed",
            )
            .values(status="pending", failure=None)
            .returning(DocumentTranslation.id)
        )
    await session.commit()

    if claimed is not None:
        await _queue_or_release(session, claimed)

    row = await session.scalar(
        select(DocumentTranslation).where(
            DocumentTranslation.attachment_id == attachment_id,
            DocumentTranslation.target_lang == target_lang,
        )
    )
    if row is None:
        raise NotFoundError("attachment not found")
    return row


async def refuse_if_the_day_is_spent(session: AsyncSession) -> None:
    """The same question at the moment of the press, where somebody is waiting.

    Sentry hears about it here and not in the worker: this is the first sign, and it
    fires once per person who presses rather than once per queued row.

    Work already ordered is not stopped here — it is stopped later, by the worker
    asking again, which is both cheaper and more accurate than trying to guess in
    advance what an unparsed document will cost.
    """
    if await usage.the_day_is_spent(session):
        sentry_sdk.capture_message("daily document translation budget spent")
        raise BudgetSpentError("today's document translation budget is spent")


async def _queue_or_release(session: AsyncSession, translation_id: uuid.UUID) -> None:
    """Hand the work to the queue, and undo the claim if the queue will not take it.

    A `pending` row nobody is working on is worse than no row at all: it is what the
    unique pair holds against every future press, so a Redis outage lasting one second
    would otherwise make that file untranslatable into that language for good.
    """
    try:
        await enqueue_document(translation_id)
    except Exception:
        await session.execute(
            update(DocumentTranslation)
            .where(DocumentTranslation.id == translation_id)
            .values(status="failed")
        )
        await session.commit()
        raise ServiceBusyError("could not queue that translation, try again in a moment")


async def translated_link(
    session: AsyncSession, store: ObjectStore, viewer: User, attachment_id: uuid.UUID
) -> str:
    """A temporary link to this file in the caller's own reading language.

    The same access check as the original, and deliberately the same function: a
    translation is the same document in different words, so anyone who may read one
    may read the other. Giving this its own rule would mean two places to get the
    answer wrong and only one of them tested the day it changed.

    **The language is the caller's and cannot be named.** It could be, and was: a
    parameter naming any of the nine, so that somebody forwarding a contract could
    fetch the German version for a German colleague. The trouble is what the answers
    say. "No such translation" and "still being made" are different replies, and a
    translation only ever exists in a language somebody in that chat reads — so
    walking the nine codes told you which languages your colleagues read. That is
    precisely the fact the attachment payload withholds, arriving through a side door.

    There is no version of the parameter that keeps the convenience and closes that:
    serving a finished translation in another language announces it just as loudly as
    refusing one does. So the convenience goes. The colleague opens the chat and
    presses the button, which is what a messenger is for.

    Handed over as `attachment` rather than shown in place, whatever the original was:
    a translated spreadsheet is something a person saves and opens, and an image is
    never translated at all.
    """
    if await visible_file(session, viewer.id, attachment_id) is None:
        raise NotFoundError("attachment not found")

    row = await session.scalar(
        select(DocumentTranslation).where(
            DocumentTranslation.attachment_id == attachment_id,
            DocumentTranslation.target_lang == viewer.reading_language,
        )
    )
    if row is None:
        raise NotFoundError("no translation of that file into that language")
    if row.status == "pending":
        raise DocumentNotReadyError("that translation is still being made")
    if row.status != "done" or row.storage_key is None:
        raise DocumentFailedError("that translation did not work")

    return store.signed_url(
        row.storage_key,
        SIGNED_URL_SECONDS,
        content_disposition("file", row.file_name),
    )
