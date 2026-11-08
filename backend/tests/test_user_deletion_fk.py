import uuid

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from app.models import Chat, ChatMember, Message, User


async def _pair_with_a_message(session):
    author = User(display_name="Author", reading_language="uk")
    reader = User(display_name="Reader", reading_language="en")
    session.add_all([author, reader])
    await session.flush()

    chat = Chat(type="direct", direct_key=f"fk-{uuid.uuid4()}")
    session.add(chat)
    await session.flush()
    session.add_all(
        [
            ChatMember(chat_id=chat.id, user_id=author.id),
            ChatMember(chat_id=chat.id, user_id=reader.id),
        ]
    )
    message = Message(
        chat_id=chat.id, sender_id=author.id, source_lang="uk", original_text="Привіт"
    )
    session.add(message)
    await session.flush()
    return author, reader, message


async def _try_delete(session, user_id) -> bool:
    try:
        async with session.begin_nested():
            await session.execute(delete(User).where(User.id == user_id))
        return False
    except IntegrityError:
        return True


async def test_deleting_a_user_who_has_sent_messages_is_refused(session):
    author, _, _ = await _pair_with_a_message(session)

    assert await _try_delete(session, author.id) is True


async def test_the_other_participants_history_survives_the_refusal(session):
    author, _, message = await _pair_with_a_message(session)
    message_id = message.id

    assert await _try_delete(session, author.id) is True

    surviving = await session.scalar(
        select(func.count()).select_from(Message).where(Message.id == message_id)
    )
    assert surviving == 1


async def test_a_user_with_no_messages_can_still_be_deleted(session):
    user = User(display_name="Nobody", reading_language="en")
    session.add(user)
    await session.flush()

    assert await _try_delete(session, user.id) is False
    assert await session.get(User, user.id) is None
