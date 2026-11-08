import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from app.models import Chat, ChatMember, Message, User


async def _mk_user(session, tag: str) -> User:
    user = User(display_name=tag.split("@")[0], reading_language="en")
    session.add(user)
    await session.flush()
    return user


async def test_chat_relationships_load_async(session):
    a = await _mk_user(session, "a@rel.com")
    b = await _mk_user(session, "b@rel.com")
    chat = Chat(type="direct")
    session.add(chat)
    await session.flush()
    session.add_all(
        [
            ChatMember(chat_id=chat.id, user_id=a.id),
            ChatMember(chat_id=chat.id, user_id=b.id),
        ]
    )
    msg = Message(chat_id=chat.id, sender_id=a.id, source_lang="en", original_text="hello")
    session.add(msg)
    await session.flush()

    loaded = await session.scalar(
        select(Chat).where(Chat.id == chat.id).options(selectinload(Chat.members))
    )
    assert {m.user_id for m in loaded.members} == {a.id, b.id}

    m = await session.scalar(
        select(Message).where(Message.id == msg.id).options(selectinload(Message.sender))
    )
    assert m.sender.id == a.id
    assert m.original_text == "hello"
    assert m.style == "auto"


async def test_unique_member_per_chat(session):
    a = await _mk_user(session, "dup@rel.com")
    chat = Chat(type="direct")
    session.add(chat)
    await session.flush()
    session.add(ChatMember(chat_id=chat.id, user_id=a.id))
    await session.flush()
    session.add(ChatMember(chat_id=chat.id, user_id=a.id))
    with pytest.raises(IntegrityError):
        await session.flush()
