import datetime as dt
import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AccessRequiredError, LastAdminError, NotFoundError
from app.core.fanout import post_commit_fanout
from app.core.phone import normalize_phone
from app.core.redis import redis_client
from app.models import Attachment, Chat, ChatMember, Message, User
from app.schemas.user import UserUpdate
from app.services import allowlist
from app.services import attachments as attachment_service
from app.services import chat as chat_service
from app.services import devices as devices_service
from app.services.chat import chat_partner_ids
from app.services.presence import hub

async def _would_leave_nobody_in_charge(session: AsyncSession, user_id: uuid.UUID) -> bool:
    """Is this person the last administrator standing.

    Three different actions can end with nobody able to open the panel — dismissing
    an administrator, cutting one off, and an administrator deleting their own
    account — and each of them looks harmless on its own. Nobody could grant the
    right back afterwards, because granting it is itself an administrator's action;
    the only way out is `scripts/make-admin.sql` in a database console. So the
    question is asked in one place and every door asks it.

    `FOR UPDATE` over the whole set, not a count: two people acting on the last two
    at the same moment would each see one other administrator and both proceed,
    leaving none. Locking every administrator row makes the second wait, and under
    READ COMMITTED Postgres re-checks the condition afterwards — so the second one
    sees the smaller set and is refused.

    Counting the flag is only honest because a revoked administrator loses it (see
    `revoke_access`). Otherwise the set would include people who cannot sign in, and
    the answer would be right about the table and wrong about the company.
    """
    admins = (await session.scalars(select(User.id).where(User.is_admin).with_for_update())).all()
    return user_id in admins and len(admins) < 2


async def delete_account(session: AsyncSession, user: User) -> tuple[set[uuid.UUID], list[str]]:
    """Erase this user and everything they authored.

    Returns whom to notify, and the stored objects the caller must erase after
    committing.

    Scope decided deliberately: the departing user's own data goes, the people
    they talked to keep theirs. Their messages are their data, and deleting the
    shared chat outright would destroy the other side's messages too — someone
    who never asked for anything.

    So each conversation survives with one member left, and the client renders the
    missing counterpart as a deleted user.

    Messages are removed BEFORE the user row on purpose: messages.sender_id is
    ondelete=RESTRICT, which exists to stop a stray user delete from silently
    shredding history. This is the one place allowed to do it, and it does it
    explicitly rather than by weakening the constraint. message_translations and
    message_deletions cascade from the message; chat_members, chat_events and
    devices cascade from the user.

    Their number stays on the allow-list, and that is the decision rather than an
    oversight: deleting an account is "erase what I wrote here", not "I have left the
    company". The person can sign up again with the same number and come back as a
    stranger — no messages, no contacts, a fresh id. Taking access away is an
    administrator's act, and it has its own endpoint.

    Refused for the last administrator. Deleting your own account is ordinary
    self-service everywhere else in the app, which is exactly why it slips past: it
    is not an administration screen and it does not feel like handing over the
    company. But the flag goes with the row, and the panel is then unreachable.
    Hand it to somebody first.
    """
    if await _would_leave_nobody_in_charge(session, user.id):
        raise LastAdminError("appoint another administrator before deleting this account")
    partners = await chat_partner_ids(session, user.id)
    user_id = user.id
    phone = user.phone

    keys = await attachment_service.keys_to_erase(session, Attachment.owner_id == user_id)

    await session.execute(delete(Message).where(Message.sender_id == user_id))
    await session.delete(user)
    await session.flush()

    empty = select(Chat.id).outerjoin(ChatMember, ChatMember.chat_id == Chat.id).where(
        ChatMember.id.is_(None)
    )
    keys += await chat_service.delete_chats(session, await session.scalars(empty))

    await _forget_in_redis(user_id, phone)
    return partners, keys


async def _forget_in_redis(user_id: uuid.UUID, phone: str | None) -> None:
    """Presence and the phone's one-time-code state.

    Not the translation cache: its key is a hash of the TEXT, so entries are
    shared across everyone who ever sent the same sentence and are not this
    user's to delete. They carry no identity and expire on their own.
    """
    keys = [f"presence:conns:{user_id}"]
    if phone:
        keys += [f"otp:code:{phone}", f"otp:attempts:{phone}", f"otp:sends:{phone}"]
    await redis_client.delete(*keys)


async def revoke_all_tokens(session: AsyncSession, user: User) -> None:
    user.token_version += 1
    await devices_service.remove_all_devices(session, user.id)
    await session.flush()


async def revoke_access(session: AsyncSession, phone: str) -> User | None:
    """Cut a number off entirely. Returns the account behind it, if there was one.

    Three things, and each alone is a different kind of half-done:

    * off the allow-list — they cannot sign in again;
    * `token_version` up — the token in their hand stops working on the next request;
    * devices gone — the phone in their pocket stops buzzing with other people's
      messages, which is the part nobody thinks of and the part a former colleague
      would notice first.

    And a fourth that is not about them: `is_admin` off, for the reason at the line
    itself. Cutting off the last administrator is refused outright — hand the panel
    over first.

    One transaction, because a partial revocation is worse than none: the admin sees
    a number vanish from the screen and believes the person is out, while a live
    session keeps reading the company's chats for the next thirty days. The caller
    commits; a failure anywhere rolls all three back and the number stays listed,
    which is the honest outcome — nothing happened, and the screen still says so.

    Being off the list is not required for the rest. A number removed by hand, or by
    the earlier non-atomic version of this endpoint, leaves an account whose token is
    still good; asking to revoke it again must finish the job rather than answer 404.
    So it is "nothing at all here" — no listing and no account — that is a 404.
    """
    phone = normalize_phone(phone)
    removed = await allowlist.remove(session, phone)
    user = await session.scalar(select(User).where(User.phone == phone))
    if user is None:
        if not removed:
            raise NotFoundError("no such number")
        return None
    if user.is_admin and await _would_leave_nobody_in_charge(session, user.id):
        raise LastAdminError("appoint another administrator before cutting this one off")
    user.is_admin = False
    await revoke_all_tokens(session, user)
    await _forget_in_redis(user.id, phone)
    return user


async def ban(session: AsyncSession, user_id: uuid.UUID) -> User:
    """Shut an account for breaking the rules. The caller commits.

    Like `revoke_access`, but for the account rather than the number — with sign-up
    open there is no list to take a number off, and a removed number would simply sign
    up again. So the mark sits on the account (`banned_at`) and is checked at sign-in
    and on every request, and nothing is taken off any list.

    The same housekeeping as a revocation: the version goes up, so the token in their
    hand stops working; the devices go, so the phone stops buzzing; and the panel goes
    if they had it. Banning the last administrator is refused for the same reason as
    cutting them off. Already banned is not an error and changes nothing, so the date
    stays the one that counts.
    """
    user = await session.get(User, user_id)
    if user is None:
        raise NotFoundError("no such user")
    if user.banned_at is not None:
        return user
    if user.is_admin and await _would_leave_nobody_in_charge(session, user.id):
        raise LastAdminError("appoint another administrator before banning this one")
    user.banned_at = dt.datetime.now(dt.timezone.utc)
    user.is_admin = False
    await revoke_all_tokens(session, user)
    await _forget_in_redis(user.id, user.phone)
    return user


async def unban(session: AsyncSession, user_id: uuid.UUID) -> None:
    """Let the account sign in again. What the ban took stays taken: the old tokens are
    dead, so they sign in afresh, and the panel is not given back."""
    user = await session.get(User, user_id)
    if user is None:
        raise NotFoundError("no such user")
    user.banned_at = None
    await session.flush()


async def appoint_admin_by_phone(session: AsyncSession, phone: str) -> User:
    user = await session.scalar(select(User).where(User.phone == normalize_phone(phone)))
    if user is None:
        raise NotFoundError("no account with this number")
    return await set_admin(session, user.id, True)


async def set_admin(session: AsyncSession, user_id: uuid.UUID, is_admin: bool) -> User:
    """Appoint or dismiss an administrator.

    The one rule: the last administrator cannot be dismissed. Without it the panel
    locks forever — nobody can grant the right, because granting it is itself an
    administrator's action, and the only way back is `scripts/make-admin.sql` in a
    database console. That is a bad afternoon, reachable by one careless click.

    Dismissing yourself is allowed as long as somebody else holds the right; they can
    give it back through the screen. This is deliberately laxer than the rule on
    removing your own number, which is refused outright — that one ends your session
    on the spot and is only undone from the same database console.

    Appointing requires that the person can actually sign in. Otherwise this is a way
    to put back exactly what `revoke_access` takes away — an administrator with no
    access, which is not a cosmetic contradiction: `_would_leave_nobody_in_charge`
    counts flags, so such a person stands in for a real administrator and the last
    working one could then dismiss themselves. Give access first, then the panel.

    Dismissing has no such condition, on purpose: a flag left over from before this
    rule must always be removable.
    """
    user = await session.get(User, user_id)
    if user is None:
        raise NotFoundError("no such user")
    if is_admin and not user.is_admin:
        if user.phone is None or not await allowlist.is_allowed(session, user.phone):
            raise AccessRequiredError("give this number access before making it an administrator")
    if user.is_admin and not is_admin and await _would_leave_nobody_in_charge(session, user_id):
        raise LastAdminError("the last administrator cannot be dismissed")
    user.is_admin = is_admin
    await session.flush()
    return user


async def update_profile(session: AsyncSession, user: User, data: UserUpdate) -> User:
    renamed = data.display_name is not None and data.display_name.strip() != user.display_name
    language_changed = (
        data.reading_language is not None and data.reading_language != user.reading_language
    )
    understood_before = list(user.understood_languages)
    if data.display_name is not None:
        user.display_name = data.display_name.strip()
    if data.reading_language is not None:
        user.reading_language = data.reading_language
    if data.understood_languages is not None or language_changed:
        extra = (
            data.understood_languages
            if data.understood_languages is not None
            else user.understood_languages
        )
        user.understood_languages = [code for code in extra if code != user.reading_language]
    if data.realtime_translation_enabled is not None:
        user.realtime_translation_enabled = data.realtime_translation_enabled
    if data.avatar_preset is not None:
        user.avatar_preset = data.avatar_preset or None
    if data.gender is not None:
        user.gender = data.gender
    await session.flush()
    await session.commit()
    if renamed:
        async with post_commit_fanout(f"user.updated {user.id}"):
            await _announce_rename(session, user)
    if language_changed or user.understood_languages != understood_before:
        async with post_commit_fanout(f"reading_language {user.id}"):
            await _tell_own_devices_the_language(user)
    return user


async def _tell_own_devices_the_language(user: User) -> None:
    """Only the person's own other devices hear of it — nobody they talk to does.

    It used to be a line in every chat they were in, "X now reads in French", and the
    client asked for it gone (2026-09-23): a change of one's own setting announced to
    every colleague read as noise, or as something they were being told to act on.
    Their translations follow on their own, since each reader's language is looked
    up when a message is translated.

    The person's other phone or laptop still needs to know, or it keeps translating
    into the old language until it next loads the profile.
    """
    await hub.send_to_users(
        {user.id},
        {
            "type": "user.updated",
            "payload": {
                "user_id": str(user.id),
                "reading_language": user.reading_language,
                "understood_languages": user.understood_languages,
            },
        },
    )


async def _announce_rename(session: AsyncSession, user: User) -> None:
    partners = await chat_partner_ids(session, user.id)
    await hub.send_to_users(
        partners | {user.id},
        {"type": "user.updated", "payload": {"user_id": str(user.id)}},
    )

async def announce_account_deleted(user_id: uuid.UUID, partners: set[uuid.UUID]) -> None:
    """Tell the people who shared a chat, so their list stops showing a live name.

    Sent after the commit: the rows are already gone, and a socket failure here
    must not roll the deletion back. Their client refetches and renders the
    missing counterpart as a deleted user.
    """
    await hub.send_to_users(
        partners, {"type": "user.deleted", "payload": {"user_id": str(user_id)}}
    )
