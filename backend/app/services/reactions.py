import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import BadRequestError
from app.core.reactions import REACTIONS
from app.models import Chat, Message, MessageReaction
from app.services.chat import blocked_partner, chat_member_ids, readable_message


async def set_reaction(
    session: AsyncSession, user_id: uuid.UUID, message_id: uuid.UUID, emoji: str | None
) -> Message:
    """Put this person's reaction on the message, or take it off with emoji=None.

    One row per person: choosing a different emoji updates the row rather than
    adding a second, which is why this is an upsert and not an insert.

    The set is checked here as well as in the payload type. Not belt and braces: the
    type is what a future REST route would quietly not have, and what lands in this
    column is rendered in every member's chat.
    """
    if emoji is not None and emoji not in REACTIONS:
        raise BadRequestError("unsupported reaction")
    message = await readable_message(session, user_id, message_id)
    if emoji is None:
        await session.execute(
            delete(MessageReaction).where(
                MessageReaction.message_id == message_id,
                MessageReaction.user_id == user_id,
            )
        )
        return message

    stmt = insert(MessageReaction).values(
        message_id=message_id, user_id=user_id, emoji=emoji
    )
    await session.execute(
        stmt.on_conflict_do_update(
            constraint="uq_message_reactions_one_per_person",
            set_={"emoji": stmt.excluded.emoji, "updated_at": func.now()},
        )
    )
    return message


async def summarise(
    session: AsyncSession, message_ids: list[uuid.UUID], hidden_reactors=()
) -> dict[uuid.UUID, list[dict]]:
    """Reactions per message, as `{emoji, user_ids}` groups, most-reacted first.

    No `count` and no `mine` field: both are derivable from user_ids, and `mine`
    could not be broadcast anyway — one fan-out frame goes to every member, so
    "did I react" has to be answered on each client from its own id.

    ponytail: sends every reactor's id rather than a page of them. A chat here
    tops out around a hundred people, so the worst case is a hundred uuids on a
    message nobody will send twice. Page it if group sizes ever grow.

    `hidden_reactors` are left out: the person a reader blocked, in a direct chat.
    """
    if not message_ids:
        return {}
    rows = await session.execute(
        select(
            MessageReaction.message_id,
            MessageReaction.emoji,
            func.array_agg(MessageReaction.user_id).label("user_ids"),
        )
        .where(
            MessageReaction.message_id.in_(message_ids),
            MessageReaction.user_id.not_in(hidden_reactors),
        )
        .group_by(MessageReaction.message_id, MessageReaction.emoji)
        .order_by(func.count().desc(), MessageReaction.emoji)
    )
    grouped: dict[uuid.UUID, list[dict]] = {}
    for message_id, emoji, user_ids in rows:
        grouped.setdefault(message_id, []).append({"emoji": emoji, "user_ids": user_ids})
    return grouped


async def for_message(
    session: AsyncSession, message_id: uuid.UUID, hidden_reactors=()
) -> list[dict]:
    return (await summarise(session, [message_id], hidden_reactors)).get(message_id, [])


async def as_seen_by(session: AsyncSession, message: Message) -> list[tuple[set, list[dict]]]:
    """Which members are sent which summary. Everyone sees every reaction, except that in
    a direct chat someone who blocked the other is not shown that person's: the blocked
    one reacts as usual and sees it stay, and the blocker never hears of it."""
    members = await chat_member_ids(session, message.chat_id)
    everyone = await for_message(session, message.id)
    chat = await session.get(Chat, message.chat_id)
    if chat is None or chat.type != "direct":
        return [(members, everyone)]
    seen = []
    for viewer in members:
        hidden = await blocked_partner(session, message.chat_id, viewer)
        summary = everyone if hidden is None else await for_message(session, message.id, {hidden})
        seen.append(({viewer}, summary))
    return seen
