import uuid

from sqlalchemy import Row, delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.phone import normalize_phone
from app.models import AllowedPhone, User


async def is_allowed(session: AsyncSession, phone: str) -> bool:
    """Whether this number may sign in. The only question sign-in asks of this module.

    With `INVITE_ONLY=false` the answer is yes for every number, and the list is kept
    rather than dropped: it is still there, unchanged, the day the switch goes back.
    Answered here and not in the two callers in `phone_auth`, so there is one place
    the gate can be open and no way for sign-in to disagree with itself about it.
    """
    if not settings.invite_only:
        return True
    return (
        await session.scalar(
            select(AllowedPhone.phone).where(AllowedPhone.phone == normalize_phone(phone))
        )
    ) is not None


async def add(
    session: AsyncSession, phone: str, note: str | None, added_by: uuid.UUID | None
) -> None:
    """Adding a number already on the list is not an error — it is how a note gets fixed.

    A blank note leaves the existing one alone rather than erasing it, so re-adding a
    number to correct its spelling cannot quietly wipe who it belongs to. This matters
    more than it looks: removing a number revokes its owner's sessions, so "delete and
    re-add" is not an innocent way to edit a note — it signs a colleague out.
    """
    stmt = pg_insert(AllowedPhone).values(
        phone=normalize_phone(phone), note=note or None, added_by=added_by
    )
    await session.execute(
        stmt.on_conflict_do_update(
            index_elements=[AllowedPhone.phone],
            set_={"note": func.coalesce(stmt.excluded.note, AllowedPhone.note)},
        )
    )
    await session.flush()


async def remove(session: AsyncSession, phone: str) -> bool:
    """Take a number off the list. True when a row was actually removed.

    This alone does NOT cut anyone off — an issued token stays valid for its full
    life. Revoking the person is `users.revoke_access`, which calls this and then
    kills their sessions and devices. Never call this one on its own to remove
    someone from the company.

    That used to be only a request, and a request is not enough here: a request's
    token is checked against `token_version`, never against this list, so a number
    taken off by any other path leaves its owner reading the company's chats for the
    rest of a thirty-day token. Checking the list on every request would cost a query
    on every call and every socket revalidation to guard against a mistake that can
    be caught before it ships — so `test_allowlist` fails the moment anything in
    `app/` other than `users.py` calls this.

    ponytail: that covers code, not a person with `psql`. A number deleted by hand in
    a console still needs `revoke_access` run for it — the endpoint does that and
    answers 204 rather than 404 for exactly this case.
    """
    result = await session.execute(
        delete(AllowedPhone).where(AllowedPhone.phone == normalize_phone(phone))
    )
    await session.flush()
    return result.rowcount > 0


async def listing(session: AsyncSession) -> list[AllowedPhone]:
    """Newest first: the list is read to check what was just done to it.

    The phone breaks ties because `created_at` defaults to `now()`, which in Postgres
    is the TRANSACTION timestamp — two numbers added in one transaction carry the same
    instant, and without a second key their order would be whatever the planner felt
    like, differing between two reads of an unchanged list.
    """
    return list(
        await session.scalars(
            select(AllowedPhone).order_by(AllowedPhone.created_at.desc(), AllowedPhone.phone)
        )
    )


async def directory(session: AsyncSession) -> list[Row]:
    """Everyone an administrator needs to see, in one query.

    Two populations that only mostly overlap: numbers allowed in, and accounts that
    exist. A number can be listed with nobody behind it yet (invited, never signed
    in), and an account can outlive its number's place on the list (access revoked,
    messages and history still there). Both have to be visible — the second especially,
    because "this person is gone but their name is still on old messages" is exactly
    what an admin comes here to check.

    Hence a FULL OUTER JOIN rather than a LEFT one plus a second query for the
    leftovers: the database does in one pass what would otherwise be two round trips
    and a merge in Python, and no shape of the data can make it N+1.

    `since` is when the number was allowed in, or — for an account no longer on the
    list — when that account was created. Not the earlier of the two: for anyone
    carried over by migration 0024 the listing timestamp is the *newer* one, because
    the seed ran long after they signed up. There is no record of when access was
    taken away; the row is deleted, not tombstoned.
    """
    has_access = AllowedPhone.phone.is_not(None)
    since = func.coalesce(AllowedPhone.created_at, User.created_at)
    rows = await session.execute(
        select(
            func.coalesce(AllowedPhone.phone, User.phone).label("phone"),
            AllowedPhone.note,
            has_access.label("has_access"),
            User.id.is_not(None).label("has_account"),
            User.id.label("user_id"),
            User.display_name,
            User.reading_language,
            func.coalesce(User.is_admin, False).label("is_admin"),
            since.label("since"),
        )
        .select_from(AllowedPhone)
        .join(User, User.phone == AllowedPhone.phone, full=True)
        .order_by(has_access.desc(), since.desc(), func.coalesce(AllowedPhone.phone, User.phone))
    )
    return list(rows)
