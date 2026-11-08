import re
import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import BadRequestError, NotFoundError
from app.models import Contact, User

MAX_MISSING_DIGITS = 4

MIN_QUERY_DIGITS = 5

_DIGITS = re.compile(r"[^0-9]")


def digits_only(raw: str) -> str:
    return _DIGITS.sub("", raw or "")


async def find_by_phone(session: AsyncSession, searcher_id: uuid.UUID, raw: str) -> list[User]:
    """Accounts whose number starts with what was typed, all but the last few digits in.

    A prefix, not a substring: people type a number left to right, and a substring
    match would let four digits from the middle sweep the directory.

    The searcher themselves is excluded. Finding your own account is never what you
    meant, and a row offering to add yourself as a contact is worse than nothing.
    """
    typed = digits_only(raw)
    if len(typed) < MIN_QUERY_DIGITS:
        return []

    stored = func.replace(User.phone, "+", "")
    stmt = (
        select(User)
        .where(
            User.id != searcher_id,
            User.phone.is_not(None),
            func.trim(User.display_name) != "",
            stored.like(f"{typed}%"),
            func.length(stored) <= len(typed) + MAX_MISSING_DIGITS,
        )
        .order_by(User.display_name)
    )
    return list(await session.scalars(stmt))


async def list_contacts(session: AsyncSession, owner_id: uuid.UUID) -> list[tuple[Contact, User]]:
    """The owner's address book, ordered by the name they see."""
    stmt = (
        select(Contact, User)
        .join(User, User.id == Contact.contact_user_id)
        .where(Contact.owner_id == owner_id)
        .order_by(func.coalesce(Contact.alias, User.display_name))
    )
    return [(contact, user) for contact, user in (await session.execute(stmt)).all()]


async def contact_ids(session: AsyncSession, owner_id: uuid.UUID) -> set[uuid.UUID]:
    return set(
        await session.scalars(
            select(Contact.contact_user_id).where(Contact.owner_id == owner_id)
        )
    )


async def known_contacts(session: AsyncSession, owner_id: uuid.UUID) -> dict[uuid.UUID, bool]:
    """Who is already in this owner's address book, and for whom they proved they had
    the number (`phone_known`). Two answers in one query, because the lookup screen
    needs both and they come from the same row."""
    rows = await session.execute(
        select(Contact.contact_user_id, Contact.phone_known).where(Contact.owner_id == owner_id)
    )
    return {contact_id: bool(proved) for contact_id, proved in rows}


async def add_contact(
    session: AsyncSession, owner_id: uuid.UUID, user_id: uuid.UUID, phone: str | None = None
) -> tuple[Contact, User]:
    """Add someone to the owner's address book.

    `phone` is the number the owner searched with. It is checked against the target
    rather than believed: a client could otherwise claim to know any number and be
    handed it back. Proving it is what makes the number visible afterwards — adding
    someone by an id picked up from a shared chat does not.
    """
    if owner_id == user_id:
        raise BadRequestError("cannot add yourself")
    target = await session.get(User, user_id)
    if target is None:
        raise NotFoundError("user not found")

    proved = bool(phone) and bool(target.phone) and digits_only(phone) == digits_only(target.phone)
    stmt = pg_insert(Contact).values(
        owner_id=owner_id, contact_user_id=user_id, phone_known=proved
    )
    stmt = (
        stmt.on_conflict_do_update(
            index_elements=["owner_id", "contact_user_id"], set_={"phone_known": True}
        )
        if proved
        else stmt.on_conflict_do_nothing(index_elements=["owner_id", "contact_user_id"])
    )
    await session.execute(stmt)
    contact = await session.scalar(
        select(Contact).where(Contact.owner_id == owner_id, Contact.contact_user_id == user_id)
    )
    assert contact is not None
    return contact, target


async def rename_contact(
    session: AsyncSession, owner_id: uuid.UUID, user_id: uuid.UUID, alias: str | None
) -> tuple[Contact, User]:
    contact = await session.scalar(
        select(Contact).where(Contact.owner_id == owner_id, Contact.contact_user_id == user_id)
    )
    if contact is None:
        raise NotFoundError("contact not found")
    cleaned = (alias or "").strip()
    contact.alias = cleaned or None
    await session.flush()
    target = await session.get(User, user_id)
    assert target is not None
    return contact, target


async def remove_contact(session: AsyncSession, owner_id: uuid.UUID, user_id: uuid.UUID) -> None:
    result = await session.execute(
        delete(Contact).where(Contact.owner_id == owner_id, Contact.contact_user_id == user_id)
    )
    if result.rowcount == 0:
        raise NotFoundError("contact not found")
