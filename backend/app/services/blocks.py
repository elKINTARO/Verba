"""Who has blocked whom. Blocking is one-way and silent: nothing here ever tells the
blocked person, and every function answers only for the blocker's side.

What a block *does* — messages that never arrive, groups nobody can add you to — is
enforced where those things happen, by asking this module."""

import datetime as dt
import hashlib
import hmac
import uuid

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import BadRequestError, NotFoundError
from app.models import Chat, ChatMember, User, UserBlock


_PHONE_KEY_LABEL = b"verba.blocked-phone.v1"


def number_hash(phone: str | None) -> str | None:
    """What is kept of a blocked person's number: an HMAC under a key derived from the
    JWT secret, the way `phone_auth._hash_code` derives its own.

    Rotating that secret makes existing hashes stop matching, so blocks on numbers that
    are already deleted stop following a new sign-up — a rare case on top of an event
    that signs everybody out anyway.
    """
    if phone is None:
        return None
    key = hmac.new(settings.jwt_secret.encode(), _PHONE_KEY_LABEL, hashlib.sha256).digest()
    return hmac.new(key, phone.encode(), hashlib.sha256).hexdigest()


async def lock_pair(session: AsyncSession, a: uuid.UUID, b: uuid.UUID) -> None:
    """Make "A blocks B" and "B writes to A" take turns, until the caller commits.

    Without it a message sent in the instant a block lands can read "not blocked" and
    commit after the block did, so the blocker receives one message they should not.
    Postgres cannot lock a row that does not exist yet, hence an advisory lock on the
    pair — the same key whichever way round it is asked, held to the end of the
    transaction, so whoever comes second sees what the first committed.
    """
    key = ":".join(sorted((str(a), str(b))))
    await session.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(key, 0))))


async def block(session: AsyncSession, blocker_id: uuid.UUID, blocked_id: uuid.UUID) -> None:
    """Idempotent: blocking someone already blocked leaves the one row there is."""
    if blocker_id == blocked_id:
        raise BadRequestError("cannot block yourself")
    await lock_pair(session, blocker_id, blocked_id)
    blocked = await session.get(User, blocked_id)
    if blocked is None:
        raise NotFoundError("user not found")
    try:
        async with session.begin_nested():
            await session.execute(
                insert(UserBlock)
                .values(blocker_id=blocker_id, blocked_id=blocked_id, blocked_phone_hash=number_hash(blocked.phone))
                .on_conflict_do_nothing(constraint="uq_user_blocks_pair")
            )
    except IntegrityError:
        # Deleted between the read above and this insert: the same answer as not found.
        raise NotFoundError("user not found") from None


async def follow_number(session: AsyncSession, user: User) -> None:
    """A new account takes over the blocks left on its number by a deleted one.

    Called where the account is created, in the same transaction, so there is no
    moment when the new account can write to someone who blocked the old one. Every
    row with the number is the old account's: `users.phone` is unique, so no live
    account can hold it while a new one is being created."""
    if user.phone is None:
        return
    await session.execute(
        update(UserBlock)
        .where(UserBlock.blocked_phone_hash == number_hash(user.phone))
        .values(blocked_id=user.id)
    )


async def unblock(session: AsyncSession, blocker_id: uuid.UUID, blocked_id: uuid.UUID) -> None:
    """Idempotent too: unblocking someone not blocked is not an error, because a second
    tap or a stale screen must not show one.

    The blocker's read marker in their direct chat goes back to the moment of the block
    if it moved on since. While the block stood the other person's messages were hidden
    from them, so opening the chat advanced that marker past messages they never saw —
    and once the block is gone the marker is shown as it is, so the person who wrote
    them would have watched them turn "read". Nothing is lost by rewinding: those
    messages are hidden, and a hidden message is not unread, so the count stays the same.
    """
    blocked_since = await session.scalar(
        delete(UserBlock)
        .where(UserBlock.blocker_id == blocker_id, UserBlock.blocked_id == blocked_id)
        .returning(UserBlock.created_at)
    )
    if blocked_since is not None:
        shared_direct_chats = (
            select(ChatMember.chat_id)
            .join(Chat, Chat.id == ChatMember.chat_id)
            .where(ChatMember.user_id == blocked_id, Chat.type == "direct")
        )
        await session.execute(
            update(ChatMember)
            .where(
                ChatMember.user_id == blocker_id,
                ChatMember.chat_id.in_(shared_direct_chats),
                ChatMember.last_read_at > blocked_since,
            )
            .values(last_read_at=blocked_since)
        )
    await session.flush()


async def blocked_users(session: AsyncSession, blocker_id: uuid.UUID) -> list[User]:
    """Most recently blocked first."""
    return list(
        await session.scalars(
            select(User)
            .join(UserBlock, UserBlock.blocked_id == User.id)
            .where(UserBlock.blocker_id == blocker_id)
            .order_by(UserBlock.created_at.desc())
        )
    )


async def blocked_ids(session: AsyncSession, blocker_id: uuid.UUID) -> set[uuid.UUID]:
    return set(
        await session.scalars(
            select(UserBlock.blocked_id).where(UserBlock.blocker_id == blocker_id)
        )
    )


async def has_blocked(session: AsyncSession, blocker_id: uuid.UUID, blocked_id: uuid.UUID) -> bool:
    return bool(await blockers_of(session, blocked_id, {blocker_id}))


async def blockers_of(session: AsyncSession, user_id: uuid.UUID, among: set) -> set[uuid.UUID]:
    """Who among these people has blocked this one."""
    if not among:
        return set()
    return set(
        await session.scalars(
            select(UserBlock.blocker_id).where(
                UserBlock.blocked_id == user_id, UserBlock.blocker_id.in_(among)
            )
        )
    )


async def blocked_since(session: AsyncSession, user_id: uuid.UUID) -> dict[uuid.UUID, dt.datetime]:
    """When each person who blocked this one did it — where their read marker stops."""
    rows = await session.execute(
        select(UserBlock.blocker_id, UserBlock.created_at).where(UserBlock.blocked_id == user_id)
    )
    return dict(rows.all())


def blocked_by_me(chat_type: str, participants, user_id: uuid.UUID, blocked: set) -> bool:
    """Only a direct chat can be blocked: a group goes on as it was."""
    if chat_type != "direct":
        return False
    return any(p.id != user_id and p.id in blocked for p in participants)
