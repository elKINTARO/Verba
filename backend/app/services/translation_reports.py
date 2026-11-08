import uuid

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError
from app.models import MessageTranslation, TranslationReport, User
from app.services.chat import readable_message

MAX_ROWS = 200


async def report(
    session: AsyncSession, reader: User, message_id: uuid.UUID, comment: str | None
) -> None:
    """Record that this reader considers the translation they were shown wrong.

    The texts are copied into the row instead of being read back later through the
    message: an edit, a re-translation or a delete would otherwise leave the linguist
    reading text nobody complained about, which is worse than no report at all.

    Nothing textual comes from the client — the pair is looked up here, from the
    reader's own reading language, so a report cannot be used to put chosen words on
    an admin screen. The comment is the one thing they write, and it is the one thing
    shown as theirs.
    """
    message = await readable_message(session, reader.id, message_id)
    if message.sender_id == reader.id:
        raise ConflictError("you cannot report your own message")
    translated_text = await session.scalar(
        select(MessageTranslation.translated_text).where(
            MessageTranslation.message_id == message_id,
            MessageTranslation.target_lang == reader.reading_language,
        )
    )
    if translated_text is None:
        raise ConflictError("this message has no translation to report")

    stmt = insert(TranslationReport).values(
        message_id=message_id,
        reporter_id=reader.id,
        source_lang=message.source_lang,
        target_lang=reader.reading_language,
        style=message.style,
        original_text=message.original_text,
        translated_text=translated_text,
        comment=comment,
    )
    await session.execute(
        stmt.on_conflict_do_update(
            constraint="uq_translation_reports_one_per_person",
            set_={
                "source_lang": stmt.excluded.source_lang,
                "target_lang": stmt.excluded.target_lang,
                "style": stmt.excluded.style,
                "original_text": stmt.excluded.original_text,
                "translated_text": stmt.excluded.translated_text,
                "comment": stmt.excluded.comment,
                "reviewed_at": None,
                "created_at": func.now(),
                "updated_at": func.now(),
            },
        )
    )


async def listing(session: AsyncSession, reviewed: bool) -> list[TranslationReport]:
    """The reports a linguist has yet to read, or the ones already dealt with.

    Newest first, and capped: the screen is a queue to work through, not an archive
    to scroll. If it ever fills up, the fix is a date filter rather than paging —
    what nobody read in two hundred reports, nobody will read on page three.
    """
    rows = await session.scalars(
        select(TranslationReport)
        .where(
            TranslationReport.reviewed_at.is_not(None)
            if reviewed
            else TranslationReport.reviewed_at.is_(None)
        )
        .order_by(TranslationReport.created_at.desc())
        .limit(MAX_ROWS)
    )
    return list(rows)


async def mark_reviewed(session: AsyncSession, report_id: uuid.UUID) -> None:
    """Take one report off the queue. Already reviewed stays reviewed, with its
    original date — two linguists pressing the same button is not a correction."""
    row = await session.get(TranslationReport, report_id)
    if row is None:
        raise NotFoundError("report not found")
    if row.reviewed_at is None:
        row.reviewed_at = func.now()
    await session.flush()
