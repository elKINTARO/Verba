import uuid

from sqlalchemy import func, literal_column, select, tuple_, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.errors import ConflictError, NotFoundError
from app.models import Attachment, ContentReport, Message, User
from app.services import attachments as attachment_service
from app.services import chat as chat_service
from app.services import users as users_service
from app.services.storage.base import ObjectStore

CONTEXT_MESSAGES = 5
MAX_ROWS = 200


async def report(
    session: AsyncSession,
    reporter: User,
    chat_id: uuid.UUID,
    message_id: uuid.UUID,
    reason: str,
    comment: str | None,
) -> bool:
    """Record that this reader finds a message abusive. True when the report is new.

    Only a message the reader can see, and not their own: the same 404 as a message
    that is not there, so a report cannot be used to probe other people's chats. The
    chat in the path has to be the message's chat, for the same reason.

    The evidence is copied in, not linked: the author can edit or delete the message
    the next minute, and the administrator has to read what was reported. Reporting
    again replaces the reason and comment and keeps the first snapshot, which is what
    was reported then. If an administrator had closed it as no violation, it goes back
    in the queue — the reader is saying they disagree, and a "thank you" that changes
    nothing would be a lie. Returns True when the administrators should be told: a new
    report, or one put back. A second tap on one that is still waiting must not page
    them again.
    """
    message = await chat_service.readable_message(session, reporter.id, message_id)
    if message.chat_id != chat_id or message.sender_id == reporter.id:
        raise NotFoundError("message not found")

    reopened = await session.execute(
        update(ContentReport)
        .where(
            ContentReport.message_id == message.id,
            ContentReport.reporter_id == reporter.id,
            ContentReport.status == "dismissed",
        )
        .values(status="open", reviewed_by=None, reviewed_at=None)
    )
    stmt = insert(ContentReport).values(
        message_id=message.id,
        chat_id=message.chat_id,
        reporter_id=reporter.id,
        reported_user_id=message.sender_id,
        reason=reason,
        comment=comment,
        snapshot=await _snapshot(session, reporter, message),
    )
    created = await session.scalar(
        stmt.on_conflict_do_update(
            constraint="uq_content_reports_one_per_person",
            set_={"reason": stmt.excluded.reason, "comment": stmt.excluded.comment},
        ).returning(literal_column("xmax = 0"))
    )
    return bool(created) or reopened.rowcount > 0


async def _snapshot(session: AsyncSession, reader: User, message: Message) -> dict:
    """The message and the five before it, as this reader saw them, with the names of
    the authors and no phone numbers. What the reader had hidden, cleared away or saw
    deleted is not in it: the administrator reads what the reporter read, no more."""
    member = await chat_service._ensure_member(session, message.chat_id, reader.id)
    visible = chat_service._visible_messages(
        message.chat_id, reader.id, reader.reading_language, member.hidden_at
    ).where(Message.deleted_at.is_(None))
    before = (
        await session.execute(
            visible.where(
                tuple_(Message.created_at, Message.id) < tuple_(message.created_at, message.id)
            )
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(CONTEXT_MESSAGES)
        )
    ).all()
    _, translated = (await session.execute(visible.where(Message.id == message.id))).one()
    names = {
        user.id: user.display_name
        for user in await chat_service.message_senders(
            session, {message.sender_id, *(m.sender_id for m, _ in before)}
        )
    }
    files = await attachment_service.attachments_for(
        session, [message.id, *(m.id for m, _ in before)]
    )
    file = files.get(message.id)

    def line(item: Message, translation: str | None) -> dict:
        """A recording keeps no translation: its words belong to those who pressed, are
        cleared with the message, and the administrator can listen to the file itself."""
        if (stored := files.get(item.id)) is not None and stored.kind == "audio":
            translation = None
        return {
            "sender": names.get(item.sender_id, ""),
            "sent_at": item.created_at.isoformat(),
            "source_lang": item.source_lang,
            "original_text": item.original_text,
            "translated_text": translation,
        }

    return {
        "message": line(message, translated),
        "target_lang": reader.reading_language,
        "attachment": {"kind": file.kind, "file_name": file.file_name} if file else None,
        "context": [line(item, translation) for item, translation in reversed(before)],
    }


async def listing(session: AsyncSession, reviewed: bool) -> list[dict]:
    """The reports waiting for an administrator, or the ones already dealt with.

    Newest first and capped, like the translation reports: a queue to work through,
    not an archive. Names are the live ones; the author's falls back to what the
    snapshot kept when the account is gone. `file_available` is asked of the database
    now, not read from the snapshot — a file removed since is no longer there to open.
    """
    reporter, author = aliased(User), aliased(User)
    rows = (
        await session.execute(
            select(ContentReport, reporter.display_name, author.display_name, author.banned_at)
            .join(reporter, reporter.id == ContentReport.reporter_id)
            .outerjoin(author, author.id == ContentReport.reported_user_id)
            .where(
                ContentReport.status != "open" if reviewed else ContentReport.status == "open"
            )
            .order_by(ContentReport.created_at.desc())
            .limit(MAX_ROWS)
        )
    ).all()
    files = await attachment_service.attachments_for(
        session, [report.message_id for report, *_ in rows if report.message_id]
    )
    latest_ban = dict(
        (
            await session.execute(
                select(ContentReport.reported_user_id, func.max(ContentReport.reviewed_at))
                .where(
                    ContentReport.status == "banned",
                    ContentReport.reported_user_id.in_(
                        list({report.reported_user_id for report, *_ in rows} - {None})
                    ),
                )
                .group_by(ContentReport.reported_user_id)
            )
        ).all()
    )
    return [
        {
            "id": report.id,
            "reason": report.reason,
            "comment": report.comment,
            "status": report.status,
            "reporter_name": reporter_name,
            "reported_name": author_name or _snapshot_message(report)["sender"],
            "author_banned": banned_at is not None,
            "can_unban": report.status == "banned"
            and banned_at is not None
            and latest_ban.get(report.reported_user_id) == report.reviewed_at,
            "message": _snapshot_message(report),
            "context": report.snapshot.get("context", []),
            "attachment": report.snapshot.get("attachment"),
            "file_available": report.message_id in files,
            "created_at": report.created_at,
            "reviewed_at": report.reviewed_at,
        }
        for report, reporter_name, author_name, banned_at in rows
    ]


def _snapshot_message(report: ContentReport) -> dict:
    """The reported message from the snapshot — an empty card if the snapshot has none.

    Never happens for a report made through `report()`, which always writes one. It is
    here so that a row written some other way cannot take the whole queue down with a
    500: the administrator sees a blank card and can still close it."""
    return report.snapshot.get("message") or {
        "sender": "",
        "sent_at": report.created_at,
        "source_lang": "",
        "original_text": "",
        "translated_text": None,
    }


async def _open_report(session: AsyncSession, report_id: uuid.UUID) -> ContentReport:
    """The report, locked, and only if nobody has dealt with it yet.

    Locked so that two administrators pressing different buttons are taken one after
    the other: the second finds it already closed and is told so, rather than
    overwriting the first one's decision.
    """
    report = await session.scalar(
        select(ContentReport).where(ContentReport.id == report_id).with_for_update()
    )
    if report is None:
        raise NotFoundError("report not found")
    if report.status != "open":
        raise ConflictError("this report has already been dealt with")
    return report


def _close(report: ContentReport, admin: User, status: str) -> None:
    report.status = status
    report.reviewed_by = admin.id
    report.reviewed_at = func.now()


async def dismiss(session: AsyncSession, admin: User, report_id: uuid.UUID) -> None:
    """No violation. The message stays as it was."""
    _close(await _open_report(session, report_id), admin, "dismissed")
    await session.flush()


async def remove(
    session: AsyncSession, admin: User, report_id: uuid.UUID
) -> tuple[Message | None, list[str]]:
    """Delete the message for everyone, the way its author could. Returns it and the
    stored objects to erase after the commit; both empty when it was already gone —
    deleted by the author, or taken with its chat — which is what was asked for."""
    report = await _open_report(session, report_id)
    erased = await _erase(session, report)
    _close(report, admin, "removed")
    await session.flush()
    return erased


async def ban(
    session: AsyncSession, admin: User, report_id: uuid.UUID
) -> tuple[Message | None, list[str], uuid.UUID]:
    """Remove the message and ban its author. Other reports on them stay in the queue.

    Refused before anything is touched when there is nobody to ban or it would be the
    administrator themselves, who would lock themselves out of the tool by it.
    """
    report = await _open_report(session, report_id)
    if report.reported_user_id is None:
        raise ConflictError("the author's account no longer exists")
    if report.reported_user_id == admin.id:
        raise ConflictError("you cannot ban yourself")
    message, keys = await _erase(session, report)
    await users_service.ban(session, report.reported_user_id)
    _close(report, admin, "banned")
    await session.flush()
    return message, keys, report.reported_user_id


async def unban(session: AsyncSession, report_id: uuid.UUID) -> None:
    """Lift the ban this report led to. The report stays `banned`: that is what was
    decided then, and the history should say so.

    Only the report behind the ban that stands now. Banned, lifted and banned again over
    a second report, the first would otherwise still offer the button — and lift a
    decision nobody was looking at.
    """
    report = await session.get(ContentReport, report_id)
    if report is None:
        raise NotFoundError("report not found")
    if report.status != "banned" or report.reported_user_id is None:
        raise ConflictError("this report did not end in a ban")
    newer = await session.scalar(
        select(ContentReport.id).where(
            ContentReport.reported_user_id == report.reported_user_id,
            ContentReport.status == "banned",
            ContentReport.reviewed_at > report.reviewed_at,
        )
    )
    if newer is not None:
        raise ConflictError("a newer ban on this account stands; lift it from that report")
    await users_service.unban(session, report.reported_user_id)


async def _erase(
    session: AsyncSession, report: ContentReport
) -> tuple[Message | None, list[str]]:
    message = await session.get(Message, report.message_id) if report.message_id else None
    if message is None or message.deleted_at is not None:
        return None, []
    return message, await chat_service._erase_for_everyone(session, message)


async def attachment_link(
    session: AsyncSession, store: ObjectStore, report_id: uuid.UUID
) -> str:
    """A ten-minute link to the file on the reported message.

    The administrator is not in the chat, so the ordinary check — membership — would
    refuse them, and it should: this is the one door, and it opens only through a
    report, only to that report's file, and only while the message is still there. A
    deleted message takes its file out of reach here as it does everywhere else.
    """
    found = await session.execute(
        select(Attachment.storage_key, Attachment.kind, Attachment.file_name)
        .join(ContentReport, ContentReport.message_id == Attachment.message_id)
        .join(Message, Message.id == Attachment.message_id)
        .where(ContentReport.id == report_id, Message.deleted_at.is_(None))
    )
    file = found.first()
    if file is None:
        raise NotFoundError("file not found")
    return store.signed_url(
        file.storage_key,
        attachment_service.SIGNED_URL_SECONDS,
        attachment_service.content_disposition(file.kind, file.file_name),
    )
