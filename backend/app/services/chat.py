import datetime as dt
import uuid
from collections import defaultdict

from sqlalchemy import (
    and_,
    case,
    delete,
    exists,
    func,
    or_,
    select,
    tuple_,
    update,
)
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.errors import (
    AlreadyInYourLanguageError,
    BadRequestError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
)
from app.models import (
    Attachment,
    Chat,
    ChatEvent,
    ChatMember,
    Message,
    MessageDeletion,
    MessageReaction,
    MessageTranslation,
    MessageTranslationAsk,
    User,
)
from app.models.message_deletion import hidden_for
from app.services import attachments as attachment_service
from app.services import blocks as blocks_service
from app.services.presence import hub
from app.services.queue import (
    ask_for_translation,
    enqueue_translation,
    is_translation_pending,
    pending_translation_ids,
)
from app.services.translation.spoken import source_text

_DEFAULT_PAGE = 30


async def readable_message(
    session: AsyncSession, user_id: uuid.UUID, message_id: uuid.UUID
) -> Message:
    """The message, if this user is allowed to act on it.

    Membership is the authorization: the join to chat_members carries no
    client-supplied chat id, so there is nothing here to distrust.

    The same three exclusions history uses, for the same reason — you cannot act on
    what you cannot see. Deleted reads as a tombstone; hidden by you is not there;
    and `hidden_at` covers clearing the chat, where a message id lingering in an old
    client cache would otherwise still be actionable.
    """
    message = await session.scalar(
        select(Message)
        .join(
            ChatMember,
            and_(ChatMember.chat_id == Message.chat_id, ChatMember.user_id == user_id),
        )
        .where(
            Message.id == message_id,
            Message.deleted_at.is_(None),
            ~hidden_for(user_id),
            or_(ChatMember.hidden_at.is_(None), Message.created_at > ChatMember.hidden_at),
        )
    )
    if message is None:
        raise NotFoundError("message not found")
    return message


async def _ensure_member(session: AsyncSession, chat_id: uuid.UUID, user_id: uuid.UUID) -> ChatMember:
    member = await session.scalar(
        select(ChatMember).where(ChatMember.chat_id == chat_id, ChatMember.user_id == user_id)
    )
    if member is None:
        raise NotFoundError("chat not found")
    return member


def _direct_key(a: uuid.UUID, b: uuid.UUID) -> str:
    return ":".join(sorted([str(a), str(b)]))


async def _find_direct_chat(session: AsyncSession, key: str) -> Chat | None:
    return await session.scalar(select(Chat).where(Chat.direct_key == key))


async def open_direct_chat(
        session: AsyncSession, current_user: User, other_user_id: uuid.UUID
) -> tuple[Chat, bool]:
    """Returns (chat, created). `created` is False when the chat already existed.

    The caller needs the distinction to decide whether to announce: re-opening an
    existing chat is just a tap on a contact, and announcing it again would fan out
    three frames to every member for nothing.
    """
    if other_user_id == current_user.id:
        raise BadRequestError("cannot open a chat with yourself")
    if await session.get(User, other_user_id) is None:
        raise NotFoundError("user not found")

    key = _direct_key(current_user.id, other_user_id)
    existing = await _find_direct_chat(session, key)
    if existing is not None:
        return existing, False

    refused = await blocks_service.has_blocked(session, other_user_id, current_user.id)
    try:
        async with session.begin_nested():
            chat = Chat(type="direct", direct_key=key)
            session.add(chat)
            await session.flush()
            session.add_all(
                [
                    ChatMember(chat_id=chat.id, user_id=current_user.id),
                    ChatMember(
                        chat_id=chat.id,
                        user_id=other_user_id,
                        hidden_at=func.now() if refused else None,
                    ),
                ]
            )
            await session.flush()
    except IntegrityError:
        # Someone else created the same direct chat between these two first.
        existing = await _find_direct_chat(session, key)
        if existing is None:
            raise
        return existing, False
    return chat, True


MAX_GROUP_MEMBERS = 100


async def _ensure_group(session: AsyncSession, chat_id: uuid.UUID, user_id: uuid.UUID) -> Chat:
    """Membership first, then type — an outsider must not learn whether a chat is
    a group by being told 'this is a direct chat' instead of 'not found'."""
    await _ensure_member(session, chat_id, user_id)
    chat = await session.get(Chat, chat_id)
    if chat is None or chat.type != "group":
        raise BadRequestError("this is not a group chat")
    return chat


async def _existing_user_ids(session: AsyncSession, ids: set[uuid.UUID]) -> set[uuid.UUID]:
    return set(await session.scalars(select(User.id).where(User.id.in_(ids))))


async def create_group_chat(
    session: AsyncSession, current_user: User, member_ids: set[uuid.UUID], title: str
) -> Chat:
    """A group and its members. The creator is always in it, whether or not they
    listed themselves. No direct_key: that column is what makes two-person chats
    unique, and two groups of the same people are legitimately different chats."""
    others = member_ids - {current_user.id}
    if not others:
        raise BadRequestError("a group needs at least one other person")
    if len(others) + 1 > MAX_GROUP_MEMBERS:
        raise BadRequestError(f"a group cannot have more than {MAX_GROUP_MEMBERS} people")
    if await _existing_user_ids(session, others) != others:
        raise NotFoundError("user not found")
    others -= await blocks_service.blockers_of(session, current_user.id, others)

    chat = Chat(type="group", title=title)
    session.add(chat)
    await session.flush()
    session.add_all(
        [ChatMember(chat_id=chat.id, user_id=uid) for uid in {current_user.id} | others]
    )
    await session.flush()
    return chat


def _membership_event(chat_id, actor_id, kind: str, target_id) -> ChatEvent:
    return ChatEvent(
        chat_id=chat_id,
        actor_id=actor_id,
        kind=kind,
        target_id=target_id,
        created_at=dt.datetime.now(dt.timezone.utc),
    )


async def add_group_members(
    session: AsyncSession, chat_id: uuid.UUID, user_id: uuid.UUID, new_ids: set[uuid.UUID]
) -> tuple[set[uuid.UUID], list[ChatEvent]]:
    """Returns the ids actually added and the system lines to show for them.
    Adding someone already in the group is a no-op, not an error — two people
    tapping the same name must not fail one, and must not leave two lines.

    A newcomer sees the whole backlog, deliberately: no visibility cutoff is
    stamped on their membership. This is a room in a company, not a thread you
    join blind — someone added to a project reads what the project said. The
    mechanism to change it already exists (ChatMember.hidden_at, which is what
    clearing a chat sets), so hiding the past would be one assignment here. It is
    left off on purpose, and a test holds it that way."""
    await _ensure_group(session, chat_id, user_id)
    present = await chat_member_ids(session, chat_id)
    to_add = new_ids - present
    if not to_add:
        return set(), []
    if len(present) + len(to_add) > MAX_GROUP_MEMBERS:
        raise BadRequestError(f"a group cannot have more than {MAX_GROUP_MEMBERS} people")
    if await _existing_user_ids(session, to_add) != to_add:
        raise NotFoundError("user not found")
    to_add -= await blocks_service.blockers_of(session, user_id, to_add)
    if not to_add:
        return set(), []

    session.add_all([ChatMember(chat_id=chat_id, user_id=uid) for uid in to_add])
    events = [_membership_event(chat_id, user_id, "member_added", uid) for uid in to_add]
    session.add_all(events)
    await session.flush()
    return to_add, events


async def delete_chats(session: AsyncSession, chat_ids) -> list[str]:
    """Delete chats, and hand back the stored objects their files leave behind.

    Every `delete(Chat)` in the codebase goes through here, and that is the point. the chat row takes its messages, the messages take their
    attachments, and the attachment row is the only thing that knows where the bytes
    are. Three different places delete a chat — the last person leaving a group, a
    direct chat deleted for everyone, and the sweep of empty rooms when an account
    goes — and the first and third of them leaked every file in the room until this
    existed. Reading the keys is part of deleting a chat, not something each caller
    has to remember.

    The caller erases the objects after committing; see `attachments.erase_objects`.
    """
    ids = list(chat_ids)
    if not ids:
        return []
    keys = await attachment_service.keys_to_erase(
        session, Attachment.message_id.in_(select(Message.id).where(Message.chat_id.in_(ids)))
    )
    await session.execute(delete(Chat).where(Chat.id.in_(ids)))
    await session.flush()
    return keys


async def remove_group_member(
    session: AsyncSession, chat_id: uuid.UUID, user_id: uuid.UUID, target_id: uuid.UUID
) -> tuple[bool, ChatEvent | None, list[str]]:
    """Removes one person; passing your own id is how you leave.

    Returns whether the chat itself is gone — the last person out takes the room with
    them, since nobody could ever open it again — the line to show for it if anyone is
    left to read it, and the stored objects to erase after committing.
    """
    await _ensure_group(session, chat_id, user_id)
    removed = await session.execute(
        delete(ChatMember).where(
            ChatMember.chat_id == chat_id, ChatMember.user_id == target_id
        )
    )
    if removed.rowcount == 0:
        raise NotFoundError("this person is not in the group")
    await session.flush()

    if not await chat_member_ids(session, chat_id):
        return True, None, await delete_chats(session, [chat_id])

    kind = "member_left" if target_id == user_id else "member_removed"
    event = _membership_event(chat_id, user_id, kind, target_id)
    session.add(event)
    await session.flush()
    return False, event, []


async def rename_group(
    session: AsyncSession, chat_id: uuid.UUID, user_id: uuid.UUID, title: str
) -> tuple[Chat, ChatEvent | None]:
    """Renames the group and returns the system line for it, or None if nothing
    actually changed — saving the name it already had is not an event, and two
    people saving the same name must not stack two identical lines."""
    chat = await _ensure_group(session, chat_id, user_id)
    if chat.title == title:
        return chat, None
    chat.title = title
    event = ChatEvent(
        chat_id=chat_id,
        actor_id=user_id,
        kind="group_renamed",
        title=title,
        created_at=dt.datetime.now(dt.timezone.utc),
    )
    session.add(event)
    await session.flush()
    return chat, event


async def get_chat_item(
        session: AsyncSession, chat_id: uuid.UUID, user_id: uuid.UUID
) -> dict:
    member = await _ensure_member(session, chat_id, user_id)
    chat = await session.get(Chat, chat_id)
    participants = (
        await session.scalars(
            select(User).join(ChatMember, ChatMember.user_id == User.id).where(
                ChatMember.chat_id == chat_id
            )
        )
    ).all()
    after_hidden = [Message.created_at > member.hidden_at] if member.hidden_at else []
    last_message = await session.scalar(
        select(Message)
        .where(Message.chat_id == chat_id, ~hidden_for(user_id), *after_hidden)
        .order_by(Message.created_at.desc(), Message.id.desc())
        .limit(1)
    )
    unread_stmt = (
        select(func.count())
        .select_from(Message)
        .where(
            Message.chat_id == chat_id,
            Message.sender_id != user_id,
            ~hidden_for(user_id),
            Message.deleted_at.is_(None),
            *after_hidden,
        )
    )
    if member.last_read_at is not None:
        unread_stmt = unread_stmt.where(Message.created_at > member.last_read_at)
    unread = await session.scalar(unread_stmt) or 0
    blocked = await blocks_service.blocked_ids(session, user_id)

    return {
        "chat": chat,
        "participants": list(participants),
        "blocked_by_me": blocks_service.blocked_by_me(chat.type, participants, user_id, blocked),
        "last_message": last_message,
        "unread_count": unread,
        "style_preference": member.style_preference,
        "realtime_translation_enabled": member.realtime_translation_enabled,
        "pinned_at": member.pinned_at,
        "archived_at": member.archived_at,
    }


async def delete_chat(
    session: AsyncSession, chat_id: uuid.UUID, user_id: uuid.UUID, scope: str
) -> tuple[set[uuid.UUID] | None, list[str]]:
    """Remove a chat from the caller's list ("me"), or delete it for everyone.

    "me" sets a per-member cutoff (hidden_at): the chat leaves the caller's list
    and its history is filtered out for them, but a NEW message brings it back
    showing only what came after — exactly WhatsApp's "Delete chat". Nobody else
    is affected.

    "everyone" hard-deletes the Chat row; Postgres cascades members, messages,
    their translations/deletions and the chat's events (every FK to chats is
    ON DELETE CASCADE). For a direct chat either participant may do this — it is
    destructive by design, the mockup offers it explicitly.

    Returns the member ids to notify on an "everyone" delete (read BEFORE the
    cascade removes them, else None) and the stored objects the caller must erase
    after committing — read before the cascade for the same reason.
    """
    member = await _ensure_member(session, chat_id, user_id)
    chat = await session.get(Chat, chat_id)
    if scope == "everyone":
        if chat is not None and chat.type != "direct":
            raise ForbiddenError("only a direct chat can be deleted for everyone")
        member_ids = await chat_member_ids(session, chat_id)
        return member_ids, await delete_chats(session, [chat_id])
    if chat is not None and chat.type == "group":
        raise ForbiddenError("leave the group instead of hiding it")
    member.hidden_at = dt.datetime.now(dt.timezone.utc)
    await session.flush()
    return None, []


async def set_chat_pinned(
    session: AsyncSession, chat_id: uuid.UUID, user_id: uuid.UUID, pinned: bool
) -> bool:
    """Pin or unpin the chat at the top of the caller's own list (per-user)."""
    member = await _ensure_member(session, chat_id, user_id)
    member.pinned_at = dt.datetime.now(dt.timezone.utc) if pinned else None
    await session.flush()
    return member.pinned_at is not None


async def set_chat_archived(
    session: AsyncSession, chat_id: uuid.UUID, user_id: uuid.UUID, archived: bool
) -> bool:
    """Archive or unarchive the chat for the caller (per-user). Moves it between
    the main list and the Archive tab; nothing is deleted."""
    member = await _ensure_member(session, chat_id, user_id)
    member.archived_at = dt.datetime.now(dt.timezone.utc) if archived else None
    await session.flush()
    return member.archived_at is not None


async def delete_message(
    session: AsyncSession,
    chat_id: uuid.UUID,
    user_id: uuid.UUID,
    message_id: uuid.UUID,
    scope: str,
) -> tuple[Message, list[str]]:
    """Delete a message for the caller only, or for everyone in the chat.

    Only the author may delete for everyone. "For me" hides the row from the
    caller's history and leaves everyone else untouched — and leaves the file alone
    with it, because the message is still there for everybody else.

    Returns the stored objects the caller must erase after committing. Empty for a
    "me" delete, and empty for a message that carried nothing.
    """
    await _ensure_member(session, chat_id, user_id)
    message = await session.get(Message, message_id)
    if message is None or message.chat_id != chat_id or message.deleted_at is not None:
        raise NotFoundError("message not found")

    if scope == "everyone":
        if message.sender_id != user_id:
            raise ForbiddenError("only the author can delete a message for everyone")
        return message, await _erase_for_everyone(session, message)

    stmt = (
        pg_insert(MessageDeletion)
        .values(message_id=message_id, user_id=user_id)
        .on_conflict_do_nothing(constraint="uq_message_deletions_msg_user")
    )
    await session.execute(stmt)
    await session.flush()
    return message, []


async def _erase_for_everyone(session: AsyncSession, message: Message) -> list[str]:
    """Take the message away from everybody: text, translations and file.

    The one body behind an author deleting their own message and an administrator
    removing a reported one, so the two cannot come to mean different things. Returns
    the stored objects the caller must erase once it has committed.
    """
    await session.execute(
        delete(MessageTranslation).where(MessageTranslation.message_id == message.id)
    )
    keys = await attachment_service.keys_to_erase(session, Attachment.message_id == message.id)
    await session.execute(delete(Attachment).where(Attachment.message_id == message.id))
    message.original_text = ""
    message.deleted_at = dt.datetime.now(dt.timezone.utc)
    await session.flush()
    return keys


async def announce_deleted(session: AsyncSession, message: Message) -> None:
    """Tell every member's open screens that this message is gone for everyone."""
    await hub.send_to_users(
        await chat_member_ids(session, message.chat_id),
        {
            "type": "message.deleted",
            "payload": {"message_id": str(message.id), "chat_id": str(message.chat_id)},
        },
    )


EDIT_WINDOW_SECONDS = 15 * 60


async def edit_message(
    session: AsyncSession,
    chat_id: uuid.UUID,
    user_id: uuid.UUID,
    message_id: uuid.UUID,
    text: str,
    source_lang: str,
) -> Message:
    """Replace the author's own text, within a window, and re-translate it.

    The window exists because the point is fixing a typo, not rewriting what other
    people have already read, quoted and answered. Fifteen minutes covers the first
    and not the second.

    Everything derived from the old text goes with it. Translations are deleted
    rather than left to be overwritten: between the edit and the new translation
    landing, a stale row would be served as if it were this message's translation,
    and that reads as the author saying something they did not. An absent row shows
    "translating…", which is true.

    Reactions go too. A 👍 on "let's do it" must not survive into "let's not" —
    nobody reacting would see the substitution, and the author would have put words
    in their mouth.

    A voice message is not edited at all. Its text is empty, so a caption typed under
    it would be the first text it ever had, and saving one would delete the translation
    of what was said — which someone paid to recognise and translate — for the sake of
    a line the recording never needed.
    """
    await _ensure_member(session, chat_id, user_id)
    message = await session.get(Message, message_id)
    if message is None or message.chat_id != chat_id or message.deleted_at is not None:
        raise NotFoundError("message not found")
    if message.sender_id != user_id:
        raise ForbiddenError("only the author can edit a message")

    attachment = (await attachment_service.attachments_for(session, [message_id])).get(message_id)
    if attachment is not None and attachment.kind == "audio":
        raise ConflictError("a voice message cannot be edited")

    age = (dt.datetime.now(dt.timezone.utc) - message.created_at).total_seconds()
    if age > EDIT_WINDOW_SECONDS:
        raise ForbiddenError("this message is too old to edit")

    if not text and attachment is None:
        raise BadRequestError("a message must keep its text or carry a file")

    if text == message.original_text:
        return message

    message.original_text = text
    message.source_lang = source_lang
    message.edited_at = dt.datetime.now(dt.timezone.utc)
    await session.execute(
        delete(MessageTranslation).where(MessageTranslation.message_id == message_id)
    )
    await session.execute(
        delete(MessageTranslationAsk).where(MessageTranslationAsk.message_id == message_id)
    )
    await session.execute(
        delete(MessageReaction).where(MessageReaction.message_id == message_id)
    )
    await session.flush()
    if text:
        await enqueue_translation(message_id)
    return message


async def request_translation(
    session: AsyncSession, chat_id: uuid.UUID, user_id: uuid.UUID, message_id: uuid.UUID
) -> None:
    """Re-queue an existing message for translation, on the reader's request.

    Needed because translation happens once, at send time, for the reading
    languages members had *then*. Someone who later switches language has no
    translation for the old history and nothing would ever produce one.

    A message with nothing but a file on it is silently done rather than refused: the
    reader asked for something that has already happened as far as they are concerned,
    and an error would be about our queue rather than about their message.
    """
    await _ensure_member(session, chat_id, user_id)
    message = await session.get(Message, message_id)
    if message is None or message.chat_id != chat_id or message.deleted_at is not None:
        raise NotFoundError("message not found")
    if message.sender_id == user_id or not await source_text(session, message):
        return
    reading_language = await session.scalar(select(User.reading_language).where(User.id == user_id))
    if message.source_lang == reading_language:
        raise AlreadyInYourLanguageError("this message is already in your language")
    await session.execute(
        pg_insert(MessageTranslationAsk)
        .values(message_id=message_id, user_id=user_id)
        .on_conflict_do_nothing(constraint="uq_message_translation_asks_msg_user")
    )
    await session.flush()
    await ask_for_translation(message_id, user_id)
    if await is_translation_pending(message_id):
        return
    await enqueue_translation(message_id)


async def set_style_preference(
    session: AsyncSession, chat_id: uuid.UUID, user_id: uuid.UUID, style: str
) -> str:
    """Set the caller's translation register for this chat. Affects new sends only."""
    member = await _ensure_member(session, chat_id, user_id)
    member.style_preference = style
    await session.flush()
    return member.style_preference


async def set_realtime_translation(
    session: AsyncSession, chat_id: uuid.UUID, user_id: uuid.UUID, enabled: bool
) -> bool:
    """Turn translation on or off for the caller in this chat. Nobody else is affected.

    Their own switch, their own chat: it is not a property of the conversation and
    the other members are neither told nor asked. Off means not translated for this
    reader at all, not merely hidden — see `READS_TRANSLATIONS`. Switching back on
    translates what arrives from then; older messages carry a "Translate" button.
    """
    member = await _ensure_member(session, chat_id, user_id)
    member.realtime_translation_enabled = enabled
    await session.flush()
    return member.realtime_translation_enabled


async def list_chats(session: AsyncSession, user_id: uuid.UUID) -> list[dict]:
    rows = (
        await session.execute(
            select(
                Chat,
                ChatMember.style_preference,
                ChatMember.pinned_at,
                ChatMember.hidden_at,
                ChatMember.archived_at,
                ChatMember.realtime_translation_enabled,
            )
            .join(ChatMember, ChatMember.chat_id == Chat.id)
            .where(ChatMember.user_id == user_id)
        )
    ).all()
    chats = [chat for chat, *_ in rows]
    style_by_chat = {chat.id: style for chat, style, _, _, _, _ in rows}
    pinned_by_chat = {chat.id: pinned for chat, _, pinned, _, _, _ in rows}
    hidden_by_chat = {chat.id: hidden for chat, _, _, hidden, _, _ in rows}
    archived_by_chat = {chat.id: archived for chat, _, _, _, archived, _ in rows}
    translating_by_chat = {chat.id: translating for chat, _, _, _, _, translating in rows}
    if not chats:
        return []
    chat_ids = [c.id for c in chats]

    participants: dict[uuid.UUID, list[User]] = defaultdict(list)
    part_rows = (
        await session.execute(
            select(ChatMember.chat_id, User).join(User, User.id == ChatMember.user_id).where(
                ChatMember.chat_id.in_(chat_ids)
            )
        )
    ).all()
    for chat_id, user in part_rows:
        participants[chat_id].append(user)

    last_rows = (
        await session.scalars(
            select(Message)
            .distinct(Message.chat_id)
            .join(ChatMember, and_(ChatMember.chat_id == Message.chat_id, ChatMember.user_id == user_id))
            .where(
                Message.chat_id.in_(chat_ids),
                ~hidden_for(user_id),
                or_(ChatMember.hidden_at.is_(None), Message.created_at > ChatMember.hidden_at),
            )
            .order_by(Message.chat_id, Message.created_at.desc(), Message.id.desc())
        )
    ).all()
    last_by_chat = {m.chat_id: m for m in last_rows}

    unread_rows = (
        await session.execute(
            select(Message.chat_id, func.count())
            .join(ChatMember, and_(ChatMember.chat_id == Message.chat_id, ChatMember.user_id == user_id))
            .where(
                Message.sender_id != user_id,
                or_(ChatMember.last_read_at.is_(None), Message.created_at > ChatMember.last_read_at),
                ~hidden_for(user_id),
                Message.deleted_at.is_(None),
                or_(ChatMember.hidden_at.is_(None), Message.created_at > ChatMember.hidden_at),
            )
            .group_by(Message.chat_id)
        )
    ).all()
    unread = {chat_id: count for chat_id, count in unread_rows}

    read_rows = (
        await session.execute(
            select(
                ChatMember.chat_id,
                func.min(ChatMember.last_read_at),
                func.count().filter(ChatMember.last_read_at.is_(None)),
            )
            .where(ChatMember.chat_id.in_(chat_ids), ChatMember.user_id != user_id)
            .group_by(ChatMember.chat_id)
        )
    ).all()
    others_read = {
        chat_id: read_at for chat_id, read_at, never_opened in read_rows if not never_opened
    }

    blocked = await blocks_service.blocked_ids(session, user_id)
    blocked_me = await blocks_service.blocked_since(session, user_id)
    for chat in chats:
        if chat.type != "direct" or others_read.get(chat.id) is None:
            continue
        for person in participants.get(chat.id, []):
            if person.id in blocked_me:
                others_read[chat.id] = min(others_read[chat.id], blocked_me[person.id])

    items = [
        {
            "chat": chat,
            "participants": participants.get(chat.id, []),
            "blocked_by_me": blocks_service.blocked_by_me(
                chat.type, participants.get(chat.id, []), user_id, blocked
            ),
            "last_message": last_by_chat.get(chat.id),
            "unread_count": unread.get(chat.id, 0),
            "style_preference": style_by_chat.get(chat.id, "auto"),
            "realtime_translation_enabled": translating_by_chat.get(chat.id, True),
            "pinned_at": pinned_by_chat.get(chat.id),
            "archived_at": archived_by_chat.get(chat.id),
            "others_read_at": others_read.get(chat.id),
        }
        for chat in chats
        if hidden_by_chat.get(chat.id) is None or chat.id in last_by_chat
    ]

    def _order(it: dict):
        active = it["last_message"].created_at if it["last_message"] else it["chat"].created_at
        pinned = it["pinned_at"]
        return (pinned is not None, pinned or active)

    items.sort(key=_order, reverse=True)
    return items


def asked_by(user_id: uuid.UUID):
    return exists().where(
        MessageTranslationAsk.message_id == Message.id, MessageTranslationAsk.user_id == user_id
    )


def translation_shown_to(user_id: uuid.UUID):
    """Whether this reader is shown the stored translation of a message.

    Not when the message is in a language they said they understand, unless they
    pressed "Translate" under it. The translation row is there anyway when someone else
    in the group needed it, and showing it to a reader who reads the original would
    answer a question they did not ask. Used by history, the chat-list preview and
    search alike, so the three cannot disagree about what a message says.

    Never to the speaker of a recording, whose reading language may be the one somebody
    else translated the words into: they are not shown the words of their own message
    (see `attachments.transcripts_for`), and a translation is the words.
    """
    understands = exists().where(
        User.id == user_id, User.understood_languages.any(Message.source_lang)
    )
    asked = asked_by(user_id)
    own_recording = and_(Message.sender_id == user_id, Message.original_text == "")
    return and_(~own_recording, or_(~understands, asked))


async def translations_for(
    session: AsyncSession, message_ids: list[uuid.UUID], reading_language: str, user_id: uuid.UUID
) -> dict[uuid.UUID, str]:
    """The reader's translation of each of these messages, where there is one. One query.

    The ids come from the reader's own chat list, so nothing here can reach a message
    they are not allowed to see."""
    if not message_ids:
        return {}
    rows = await session.execute(
        select(MessageTranslation.message_id, MessageTranslation.translated_text).where(
            MessageTranslation.message_id.in_(message_ids),
            MessageTranslation.target_lang == reading_language,
            MessageTranslation.message_id == Message.id,
            translation_shown_to(user_id),
        )
    )
    return {message_id: text for message_id, text in rows.all()}


async def unread_totals(
    session: AsyncSession, user_ids: list[uuid.UUID]
) -> dict[uuid.UUID, int]:
    """How many messages each of these people has not read, across all their chats.

    The number on the app icon. It must agree with the chat list, so it counts by the
    list's own rules — not your own messages, not deleted ones, not ones hidden for
    you, nothing from before you hid the chat — and adds the chats up. One query for
    every recipient of a push, not one per person."""
    if not user_ids:
        return {}
    # ponytail: counted afresh for every push fan-out; cache per user in Redis if the load test shows it
    rows = await session.execute(
        select(ChatMember.user_id, func.count(Message.id))
        .join(Message, Message.chat_id == ChatMember.chat_id)
        .where(
            ChatMember.user_id.in_(user_ids),
            Message.sender_id != ChatMember.user_id,
            Message.deleted_at.is_(None),
            or_(ChatMember.last_read_at.is_(None), Message.created_at > ChatMember.last_read_at),
            or_(ChatMember.hidden_at.is_(None), Message.created_at > ChatMember.hidden_at),
            ~hidden_for(ChatMember.user_id),
        )
        .group_by(ChatMember.user_id)
    )
    return {user_id: count for user_id, count in rows.all()}


def _encode_cursor(message: Message) -> str:
    return f"{message.created_at.isoformat()}|{message.id}"


def _decode_cursor(cursor: str) -> tuple[dt.datetime, uuid.UUID]:
    ts_str, id_str = cursor.rsplit("|", 1)
    return dt.datetime.fromisoformat(ts_str), uuid.UUID(id_str)


def _visible_messages(
    chat_id: uuid.UUID, user_id: uuid.UUID, reading_language: str, hidden_at: dt.datetime | None
):
    """Every message in this chat the user is allowed to see, with their translation."""
    after_hidden = [Message.created_at > hidden_at] if hidden_at else []
    return (
        select(
            Message,
            case(
                (translation_shown_to(user_id), MessageTranslation.translated_text), else_=None
            ).label("translated_text"),
        )
        .outerjoin(
            MessageTranslation,
            and_(
                MessageTranslation.message_id == Message.id,
                MessageTranslation.target_lang == reading_language,
            ),
        )
        .where(Message.chat_id == chat_id, ~hidden_for(user_id), *after_hidden)
    )


async def _anchor_of(
    session: AsyncSession, base, message_id: uuid.UUID
) -> tuple[dt.datetime, uuid.UUID] | None:
    """Where the anchor message sits, or None if this user cannot see it.

    None is not an error: search hands us an id that may have been deleted in the
    seconds since. Falling back to the newest page shows the conversation instead of
    an error screen, and the client's jump simply finds nothing to scroll to.
    """
    found = await session.scalar(
        base.with_only_columns(Message.created_at).where(Message.id == message_id).limit(1)
    )
    return (found, message_id) if found else None


async def _decorate(
    session: AsyncSession, page, user_id: uuid.UUID
) -> list[tuple[Message, str | None, bool]]:
    """Each message with its translation and whether one is on its way for this reader.

    Not on its way for a reader who understands the language and did not ask: the
    worker leaves them out, so a "translating…" for them would never be answered. Nor
    for a recording they did not press: only those who asked are translated for.
    """
    waiting = [m.id for m, translated in page if translated is None and m.deleted_at is None]
    wanted = (
        set(
            await session.scalars(
                select(Message.id).where(
                    Message.id.in_(waiting),
                    translation_shown_to(user_id),
                    or_(Message.original_text != "", asked_by(user_id)),
                )
            )
        )
        if waiting
        else set()
    )
    pending = await pending_translation_ids(wanted)
    return [(m, translated, m.id in pending) for m, translated in page]


async def list_messages(
    session: AsyncSession,
    chat_id: uuid.UUID,
    user_id: uuid.UUID,
    reading_language: str,
    cursor: str | None = None,
    limit: int = _DEFAULT_PAGE,
    around: uuid.UUID | None = None,
    after: str | None = None,
) -> tuple[
    list[tuple[Message, str | None, bool]],
    list[tuple[ChatEvent, str, str | None]],
    str | None,
    str | None,
]:
    """History with each message's translation into the caller's reading language.

    Left join: a message has no row when it needs no translation (already in the
    caller's language) or when the worker hasn't finished it yet — both surface as
    None. The third element separates those two: True means a translation is
    genuinely in flight. Without it the client had to guess from a local flag that
    any refetch wiped, and guessing wrong makes it re-request a paid translation.

    Three modes, all returning newest-first:
      default    the tail of the conversation, `cursor` walking backwards into it
      around=id  a window centred on one message, so search can land on it
      after=cur  the messages newer than `cur`, for reading forward out of a window

    Returns (messages, events, next_cursor, prev_cursor). next_cursor walks towards
    older, prev_cursor towards newer; either is None when that end is reached.

    Also returns the system events (with the actor's name) that fall in the same
    time window as this page, so the client can interleave them by timestamp. They
    are a separate list, not merged into messages: an event is not a message and
    must not touch unread counts, previews or the hidden-for-me filter.
    """
    member = await _ensure_member(session, chat_id, user_id)
    base = _visible_messages(chat_id, user_id, reading_language, member.hidden_at)
    newest_first = (Message.created_at.desc(), Message.id.desc())
    oldest_first = (Message.created_at.asc(), Message.id.asc())
    position = tuple_(Message.created_at, Message.id)

    def at(raw: str) -> tuple[dt.datetime, uuid.UUID]:
        try:
            return _decode_cursor(raw)
        except (ValueError, AttributeError):
            raise BadRequestError("invalid cursor")

    anchor = await _anchor_of(session, base, around) if around else None

    if anchor:
        half = max(limit // 2, 1)
        older = (
            await session.execute(
                base.where(position <= tuple_(*anchor)).order_by(*newest_first).limit(half + 1)
            )
        ).all()
        newer = (
            await session.execute(
                base.where(position > tuple_(*anchor)).order_by(*oldest_first).limit(half)
            )
        ).all()
        page = list(reversed(newer)) + list(older[:half])
        items = await _decorate(session, page, user_id)
        next_cursor = _encode_cursor(items[-1][0]) if len(older) > half and items else None
        prev_cursor = _encode_cursor(items[0][0]) if len(newer) == half and items else None
        return items, [], next_cursor, prev_cursor

    if after:
        ts, mid = at(after)
        rows = (
            await session.execute(
                base.where(position > tuple_(ts, mid)).order_by(*oldest_first).limit(limit + 1)
            )
        ).all()
        has_more = len(rows) > limit
        items = await _decorate(session, list(reversed(rows[:limit])), user_id)
        prev_cursor = _encode_cursor(items[0][0]) if has_more and items else None
        return items, [], None, prev_cursor

    stmt = base
    if cursor:
        ts, mid = at(cursor)
        stmt = stmt.where(position < tuple_(ts, mid))
    stmt = stmt.order_by(*newest_first).limit(limit + 1)

    rows = (await session.execute(stmt)).all()
    has_more = len(rows) > limit
    items = await _decorate(session, rows[:limit], user_id)
    next_cursor = _encode_cursor(items[-1][0]) if has_more and items else None

    oldest_ts = items[-1][0].created_at if items else None
    cursor_tuple = at(cursor) if cursor else None
    events = await _events_in_window(
        session, chat_id, oldest_ts, cursor_tuple, limit, member.hidden_at
    )
    return items, events, next_cursor, None


async def _events_in_window(
    session: AsyncSession,
    chat_id: uuid.UUID,
    oldest_ts: "dt.datetime | None",
    cursor_tuple: "tuple[dt.datetime, uuid.UUID] | None",
    limit: int,
    hidden_at: "dt.datetime | None" = None,
) -> list[tuple[ChatEvent, str, str | None]]:
    """Returns (event, actor name, target name). The target join is an outer one:
    only the membership kinds have one, and a language change must still come
    back rather than being silently dropped by an inner join."""
    target = aliased(User)
    stmt = (
        select(ChatEvent, User.display_name, target.display_name)
        .join(User, User.id == ChatEvent.actor_id)
        .outerjoin(target, target.id == ChatEvent.target_id)
        .where(ChatEvent.chat_id == chat_id, ChatEvent.kind != _RETIRED_EVENT_KIND)
    )
    if hidden_at is not None:
        stmt = stmt.where(ChatEvent.created_at > hidden_at)
    if oldest_ts is not None:
        stmt = stmt.where(ChatEvent.created_at >= oldest_ts)
    if cursor_tuple is not None:
        stmt = stmt.where(
            tuple_(ChatEvent.created_at, ChatEvent.id) < tuple_(*cursor_tuple)
        )
    stmt = stmt.order_by(ChatEvent.created_at.desc(), ChatEvent.id.desc()).limit(limit)
    return [(ev, actor, target_name) for ev, actor, target_name in (await session.execute(stmt)).all()]


_RETIRED_EVENT_KIND = "reading_language_changed"
"""No longer written; the rows from before are left in place and kept out of history."""


def chat_event_frame(event: ChatEvent, actor_name: str, target_name: str | None = None) -> dict:
    """One shape for the event over both REST (history) and WS (live)."""
    return {
        "type": "chat.event",
        "payload": {
            "id": str(event.id),
            "chat_id": str(event.chat_id),
            "actor_id": str(event.actor_id),
            "actor_name": actor_name,
            "target_id": str(event.target_id) if event.target_id else None,
            "target_name": target_name,
            "kind": event.kind,
            "lang": event.lang,
            "title": event.title,
            "created_at": event.created_at.isoformat(),
        },
    }


async def mark_read(
    session: AsyncSession, chat_id: uuid.UUID, user_id: uuid.UUID
) -> dt.datetime:
    """Mark the chat read and return when, so the other side can be told.

    Read back rather than stamped in Python: unread counts compare this against
    Message.created_at, which the database writes. Two clocks would put messages
    on the wrong side of the line by however far the app and the database drift.
    """
    member = await _ensure_member(session, chat_id, user_id)
    member.last_read_at = func.now()
    await session.flush()
    await session.refresh(member, ["last_read_at"])
    return member.last_read_at


async def read_receipt_audience(
    session: AsyncSession, chat_id: uuid.UUID, reader_id: uuid.UUID
) -> set[uuid.UUID]:
    """Everyone else in the chat but someone the reader blocked: for them the reader's
    marker stays where the block put it."""
    others = await chat_member_ids(session, chat_id) - {reader_id}
    others.discard(await blocked_partner(session, chat_id, reader_id))
    return others


async def blocked_partner(
    session: AsyncSession, chat_id: uuid.UUID, user_id: uuid.UUID
) -> uuid.UUID | None:
    """The other person in this direct chat, if this user has blocked them."""
    partner = await direct_partner(session, chat_id, user_id)
    if partner is not None and await blocks_service.has_blocked(session, user_id, partner):
        return partner
    return None


async def send_message(
    session: AsyncSession,
    sender: User,
    chat_id: uuid.UUID,
    text: str,
    source_lang: str,
    reply_to_id: uuid.UUID | None = None,
    attachment_id: uuid.UUID | None = None,
) -> Message:
    """In a direct chat a block decides where the message goes. The blocker cannot
    write until they unblock. The blocked person can, and is told nothing: the message
    is stored and hidden for the blocker at once, so their history, unread count, push,
    socket and translation all pass it by — each of those already skips what is hidden."""
    member = await _ensure_member(session, chat_id, sender.id)
    partner = await direct_partner(session, chat_id, sender.id)
    if partner is not None:
        await blocks_service.lock_pair(session, sender.id, partner)
    if partner is not None and await blocked_partner(session, chat_id, sender.id):
        raise ForbiddenError("unblock this person to write to them")
    if reply_to_id is not None:
        await _ensure_quotable(session, chat_id, reply_to_id)
    message = Message(
        chat_id=chat_id,
        sender_id=sender.id,
        source_lang=source_lang,
        original_text=text,
        style=member.style_preference,
        reply_to_id=reply_to_id,
    )
    session.add(message)
    await session.flush()
    if attachment_id is not None:
        kind = await _attach(session, message.id, sender.id, attachment_id)
        if kind == "audio" and text:
            raise BadRequestError("a voice message carries no text")
    if partner is not None and await blocks_service.has_blocked(session, partner, sender.id):
        session.add(MessageDeletion(message_id=message.id, user_id=partner))
        await session.flush()
    return message


async def direct_partner(
    session: AsyncSession, chat_id: uuid.UUID, user_id: uuid.UUID
) -> uuid.UUID | None:
    """The other person in a direct chat; None in a group."""
    return await session.scalar(
        select(ChatMember.user_id)
        .join(Chat, Chat.id == ChatMember.chat_id)
        .where(ChatMember.chat_id == chat_id, Chat.type == "direct", ChatMember.user_id != user_id)
    )


async def readers_of(session: AsyncSession, message: Message) -> set[uuid.UUID]:
    """The members who have this message: all of them but whoever hid it for themselves,
    which is also how a block keeps a message from the blocker."""
    hid = select(MessageDeletion.user_id).where(MessageDeletion.message_id == message.id)
    return set(
        await session.scalars(
            select(ChatMember.user_id).where(
                ChatMember.chat_id == message.chat_id, ChatMember.user_id.not_in(hid)
            )
        )
    )


async def _attach(
    session: AsyncSession, message_id: uuid.UUID, sender_id: uuid.UUID, attachment_id: uuid.UUID
) -> str:
    """Put an uploaded file on the message being sent, if it is the sender's to send.

    Three conditions, and each of them is load-bearing. It must exist. It must belong
    to whoever is sending — without that, anyone holding an id could staple somebody
    else's file to their own message, and the authorisation written in 1.5 would then
    wave it through for every member of that chat, because by then it really is
    "attached to a chat I am in". It must not already be on a message, or the same
    photo would move from an old bubble to a new one and leave a hole where it was.

    All three live in the `WHERE` of a single `UPDATE` rather than in a `SELECT` before
    it, so two frames racing with the same id cannot both pass the check: the second
    one matches nothing and is refused. In the same transaction as the message itself,
    so a refusal takes the message with it and there is no bubble pointing at a file
    that was never bound.

    One message for all three. Which of them failed is not the sender's business, and
    telling them apart would turn a guessed id into a way to learn what other people
    have sent.
    """
    bound = await session.execute(
        update(Attachment)
        .where(
            Attachment.id == attachment_id,
            Attachment.owner_id == sender_id,
            Attachment.message_id.is_(None),
        )
        .values(message_id=message_id)
        .returning(Attachment.kind)
    )
    row = bound.first()
    if row is None:
        raise BadRequestError("that attachment cannot be sent")
    return row[0]


async def _ensure_quotable(
    session: AsyncSession, chat_id: uuid.UUID, reply_to_id: uuid.UUID
) -> None:
    """The quoted message must live in this same conversation.

    Without this, a member could quote a message id from a chat they are not in.
    The client renders quotes from what it has loaded, so nothing would leak
    immediately — but the reference would be stored, and any later feature that
    resolves it server-side would hand the text to people who were never in that
    conversation. Refuse at the door instead.
    """
    belongs = await session.scalar(
        select(Message.id).where(Message.id == reply_to_id, Message.chat_id == chat_id)
    )
    if belongs is None:
        raise BadRequestError("quoted message is not in this chat")


async def announce_chat_opened(session: AsyncSession, chat_id: uuid.UUID) -> None:
    """Tell every member that this chat exists, and who in it is online right now.

    Opening a chat used to be silent, which left the other side stale in two ways at
    once: their chat list did not show the new conversation, and presence never
    arrived — presence is only broadcast to `chat_partner_ids`, and until this chat
    existed the two were not partners. The 50s snapshot sweep eventually healed it,
    so the online dot and the typing line looked broken for up to a minute after a
    first contact.

    Sent through the hub, so it reaches members connected to any instance. Called
    only for a genuinely new chat — see the `created` flag from `open_direct_chat`.

    Not told to anyone who has the chat cleared already, which in a new chat can only
    be the person who blocked its opener.
    """
    member_ids = set(
        await session.scalars(
            select(ChatMember.user_id).where(
                ChatMember.chat_id == chat_id, ChatMember.hidden_at.is_(None)
            )
        )
    )
    if not member_ids:
        return
    await hub.send_to_users(
        member_ids, {"type": "chat.created", "payload": {"chat_id": str(chat_id)}}
    )

    online = await hub.online_among(member_ids)
    for member_id in member_ids:
        others = member_ids - {member_id}
        if not others:
            continue
        await hub.send_to_users(
            others,
            {
                "type": "presence.update",
                "payload": {
                    "user_id": str(member_id),
                    "status": "online" if str(member_id) in online else "offline",
                },
            },
        )


async def member_display_name(session: AsyncSession, user_id: uuid.UUID) -> str | None:
    """Read before the removal, while the row is still there to read."""
    return await session.scalar(select(User.display_name).where(User.id == user_id))


async def message_senders(session: AsyncSession, sender_ids: set[uuid.UUID]) -> list[User]:
    """The people behind a page of messages, looked up in `users` — not in the
    chat's membership, which is exactly the list that has stopped containing them.

    Someone removed from a group leaves their messages behind. Without this the
    client has an id it cannot resolve and prints "deleted user" over words that
    a perfectly present colleague wrote last week.
    """
    if not sender_ids:
        return []
    return list(await session.scalars(select(User).where(User.id.in_(sender_ids))))


async def chat_member_ids(session: AsyncSession, chat_id: uuid.UUID) -> set[uuid.UUID]:
    return set(await session.scalars(select(ChatMember.user_id).where(ChatMember.chat_id == chat_id)))


async def chat_partner_ids(session: AsyncSession, user_id: uuid.UUID) -> set[uuid.UUID]:
    my_chats = select(ChatMember.chat_id).where(ChatMember.user_id == user_id).scalar_subquery()
    rows = await session.scalars(
        select(ChatMember.user_id)
        .where(ChatMember.chat_id.in_(my_chats), ChatMember.user_id != user_id)
        .distinct()
    )
    return set(rows)






