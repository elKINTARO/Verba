import uuid

import pytest

from app.core.errors import NotFoundError
from app.models import Chat, ChatMember, Message, User
from app.services import chat as chat_service


async def _mk_user(session, tag: str) -> User:
    user = User(display_name=tag.split("@")[0], reading_language="en")
    session.add(user)
    await session.flush()
    return user


async def _mk_direct_chat(session, a: User, b: User) -> Chat:
    chat = Chat(type="direct")
    session.add(chat)
    await session.flush()
    session.add_all(
        [ChatMember(chat_id=chat.id, user_id=a.id), ChatMember(chat_id=chat.id, user_id=b.id)]
    )
    await session.flush()
    return chat


async def test_send_message_persists_original(session):
    a = await _mk_user(session, "senda@x.com")
    b = await _mk_user(session, "sendb@x.com")
    chat = await _mk_direct_chat(session, a, b)

    msg = await chat_service.send_message(session, a, chat.id, "  hi there  ", "en")
    assert isinstance(msg.id, uuid.UUID)
    assert msg.original_text == "  hi there  "
    assert msg.sender_id == a.id
    assert msg.source_lang == "en"


async def test_send_message_requires_membership(session):
    a = await _mk_user(session, "ma@x.com")
    b = await _mk_user(session, "mb@x.com")
    outsider = await _mk_user(session, "out@x.com")
    chat = await _mk_direct_chat(session, a, b)

    with pytest.raises(NotFoundError):
        await chat_service.send_message(session, outsider, chat.id, "sneaky", "en")


async def test_member_and_partner_ids(session):
    a = await _mk_user(session, "pa@x.com")
    b = await _mk_user(session, "pb@x.com")
    chat = await _mk_direct_chat(session, a, b)

    assert await chat_service.chat_member_ids(session, chat.id) == {a.id, b.id}
    assert await chat_service.chat_partner_ids(session, a.id) == {b.id}
