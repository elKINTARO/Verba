import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_admin, get_object_store, get_people_admin, get_session
from app.core.errors import ConflictError
from app.core.fanout import post_commit_fanout
from app.core.phone import normalize_phone
from app.models import User
from app.schemas.admin import (
    AdminAppointment,
    AdminFlagUpdate,
    AdminUserRow,
    AllowedPhoneCreate,
    AllowedPhoneRemove,
    TranslationReportRow,
    UsageSummary,
)
from app.schemas.content_report import ContentReportRow, FileLink
from app.services import allowlist
from app.services import attachments as attachments_service
from app.services import chat as chat_service
from app.services import content_reports
from app.services import translation_reports
from app.services import usage as usage_service
from app.services import users as users_service
from app.services.presence import REVOKED_FRAME, hub
from app.services.storage.base import ObjectStore

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/users", response_model=list[AdminUserRow])
async def list_users(
    _: User = Depends(get_people_admin),
    session: AsyncSession = Depends(get_session),
) -> list:
    """The whole company on one screen — about a hundred rows, so no paging.

    Deliberate: paging a list this size costs a cursor, a scroll handler and a
    "load more" that hides the person you were looking for. If it ever grows past a
    few hundred, add a search box before paging — an admin looking for one number
    wants to type it, not scroll.
    """
    return await allowlist.directory(session)


@router.get("/usage", response_model=UsageSummary)
async def usage(
    days: int = Query(30, ge=1, le=usage_service.MAX_DAYS),
    _: User = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
) -> UsageSummary:
    """What translation has cost lately. An estimate from our own rows, not a bill.

    `days` is bounded rather than free: the aggregate is cheap because the window is
    small, and an unbounded one would read the whole table for anybody who typed a
    large number into the address bar.
    """
    return await usage_service.summary(session, days)


@router.get("/translation-reports", response_model=list[TranslationReportRow])
async def list_translation_reports(
    status: Literal["new", "reviewed"] = "new",
    _: User = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
) -> list:
    """What readers say we translated badly. Newest first, capped in the service.

    Open to any administrator, gate or no gate, for the same reason as the costs: it
    is the client's own quality signal and it holds nobody's name — see
    `TranslationReportRow` for what is deliberately left out of a row.
    """
    return await translation_reports.listing(session, reviewed=status == "reviewed")


@router.patch("/translation-reports/{report_id}", status_code=204)
async def review_translation_report(
    report_id: uuid.UUID,
    _: User = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
) -> None:
    """Mark one report read, which takes it off the queue.

    No body and no way back: "reviewed" here means a person looked at it, and
    un-reviewing would only be useful for hiding that they did. A report that needs
    acting on twice is a note to keep elsewhere, not a row to flip.
    """
    await translation_reports.mark_reviewed(session, report_id)
    await session.commit()


@router.get("/content-reports", response_model=list[ContentReportRow])
async def list_content_reports(
    status: Literal["new", "reviewed"] = "new",
    _: User = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
) -> list:
    """What readers say is abusive, each with the message and what came before it.

    Open to any administrator, gate or no gate: with sign-up open this is the only way
    to act on abuse, and a report is shown by name only — see `ContentReportRow`.
    """
    return await content_reports.listing(session, reviewed=status == "reviewed")


@router.post("/content-reports/{report_id}/dismiss", status_code=204)
async def dismiss_content_report(
    report_id: uuid.UUID,
    admin: User = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
) -> None:
    """No violation: close the report and leave the message be."""
    await content_reports.dismiss(session, admin, report_id)
    await session.commit()


@router.post("/content-reports/{report_id}/remove", status_code=204)
async def remove_reported_message(
    report_id: uuid.UUID,
    admin: User = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
) -> None:
    """Delete the reported message for everyone, as its author could, and close the
    report. The same frame goes out to the chat's members, and the file's bytes are
    erased once the commit has gone through."""
    message, keys = await content_reports.remove(session, admin, report_id)
    await session.commit()
    await attachments_service.erase_objects(keys)
    if message is not None:
        async with post_commit_fanout(f"message.deleted {message.id}"):
            await chat_service.announce_deleted(session, message)


@router.post("/content-reports/{report_id}/ban", status_code=204)
async def ban_reported_author(
    report_id: uuid.UUID,
    admin: User = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
) -> None:
    """Delete the reported message and ban its author, then close the report.

    The author's open socket is told at once, as for a revoked number; a client that
    misses the frame is locked out by the version check anyway. Their other reports
    stay in the queue — each is its own message.
    """
    message, keys, author_id = await content_reports.ban(session, admin, report_id)
    await session.commit()
    await attachments_service.erase_objects(keys)
    if message is not None:
        async with post_commit_fanout(f"message.deleted {message.id}"):
            await chat_service.announce_deleted(session, message)
    async with post_commit_fanout(f"session.revoked {author_id}"):
        await hub.send_to_users({author_id}, {"type": REVOKED_FRAME, "payload": {}})


@router.post("/content-reports/{report_id}/unban", status_code=204)
async def unban_reported_author(
    report_id: uuid.UUID,
    _: User = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
) -> None:
    """Lift the ban this report led to. The report keeps its `banned` status."""
    await content_reports.unban(session, report_id)
    await session.commit()


@router.get("/content-reports/{report_id}/attachment", response_model=FileLink)
async def reported_attachment(
    report_id: uuid.UUID,
    _: User = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
    store: ObjectStore = Depends(get_object_store),
) -> FileLink:
    """A short-lived link to the file on the reported message — the one file of a
    chat an administrator can reach, and only through its report."""
    return FileLink(url=await content_reports.attachment_link(session, store, report_id))


@router.post("/allowed-phones", status_code=204)
async def allow_phone(
    body: AllowedPhoneCreate,
    admin: User = Depends(get_people_admin),
    session: AsyncSession = Depends(get_session),
) -> None:
    """Let a number sign in. Adding one that is already listed is not an error — it
    is how a note gets corrected, and the service keeps the old note when the new one
    is blank. No response body: the caller re-reads the list, which costs one query.
    """
    await allowlist.add(session, body.phone, body.note, admin.id)
    await session.commit()


@router.delete("/allowed-phones", status_code=204)
async def disallow_phone(
    body: AllowedPhoneRemove,
    admin: User = Depends(get_people_admin),
    session: AsyncSession = Depends(get_session),
) -> None:
    """Cut a number off: off the list, tokens dead, devices silenced. One transaction.

    What each piece does is in `users.revoke_access`. What belongs here is the last
    step, which deliberately sits *outside* the transaction: the open socket is told
    at once instead of finding out on its next minute-long revalidation. That frame is
    a courtesy, never the revocation — a client that misses it is already locked out
    by the version check, which is why a Redis failure here is swallowed and logged
    rather than allowed to undo a commit that has already happened.

    404 rather than a silent 204 when there is nothing here at all: a mistyped digit
    and a successful removal must not look the same to whoever is doing it.

    An admin cannot remove their own number. Not a permission model — just the one
    mistake that logs you out of the tool you need to undo it (recovery is
    `scripts/make-admin.sql`, i.e. a database console someone has to find).

    An admin CAN remove another admin's, and that is deliberate: somebody has to be
    able to cut off a colleague who left, including one who had the panel. The pair of
    rules leaves exactly one guarantee — whoever is holding the screen cannot lose
    access by using it — and no way for the company to end up with nobody in charge.
    """
    if normalize_phone(body.phone) == admin.phone:
        raise ConflictError("you cannot remove your own access")
    user = await users_service.revoke_access(session, body.phone)
    user_id = user.id if user is not None else None
    await session.commit()
    if user_id is not None:
        async with post_commit_fanout(f"session.revoked {user_id}"):
            await hub.send_to_users({user_id}, {"type": REVOKED_FRAME, "payload": {}})


@router.patch("/users/{user_id}/admin", status_code=204)
async def set_admin(
    user_id: uuid.UUID,
    body: AdminFlagUpdate,
    admin: User = Depends(get_people_admin),
    session: AsyncSession = Depends(get_session),
) -> None:
    """Appoint or dismiss an administrator. The rule that matters — the last one
    cannot be dismissed — lives in `users.set_admin`, with why.

    A user id in the path, not a number: an id is meaningless outside this database,
    so unlike a phone it can sit in an access log without being personal data.

    Nothing is revoked here. Dismissing an administrator takes away the panel, not
    the account — they stay a colleague with their chats and their session intact.
    Cutting someone off is the other endpoint, and keeping the two apart is the point:
    "you no longer manage the list" and "you no longer work here" are different
    sentences and must not be one button.
    """
    await users_service.set_admin(session, user_id, body.is_admin)
    await session.commit()


@router.post("/admins", status_code=204)
async def appoint_admin(
    body: AdminAppointment,
    _: User = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
) -> None:
    """Make the account behind a number an administrator.

    By number, in the body, because this is the way in that works without the people
    screen: an administrator types the number they already know, and nothing in the
    reply lists anyone. 404 when no account has that number, so a typo is not mistaken
    for success. The appointee's own screens are told at once, so the costs appear
    without signing out and back in.
    """
    user = await users_service.appoint_admin_by_phone(session, body.phone)
    await session.commit()
    async with post_commit_fanout(f"user.updated {user.id}"):
        await hub.send_to_users(
            {user.id}, {"type": "user.updated", "payload": {"user_id": str(user.id)}}
        )
