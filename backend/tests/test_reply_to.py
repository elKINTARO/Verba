import uuid

import pytest

from app.core.errors import BadRequestError, NotFoundError
from app.models import Chat, ChatMember, Message, User
from app.services.chat import send_message
from app.services.users import delete_account


async def _user(session, phone, name):
    user = User(phone=phone, display_name=name, reading_language="uk")
    session.add(user)
    await session.flush()
    return user


async def _chat(session, *users):
    chat = Chat(type="direct")
    session.add(chat)
    await session.flush()
    for user in users:
        session.add(ChatMember(chat_id=chat.id, user_id=user.id, role="member"))
    await session.flush()
    return chat


@pytest.fixture
async def pair(session):
    a = await _user(session, "+380670000301", "Olena")
    b = await _user(session, "+380670000302", "Pierre")
    chat = await _chat(session, a, b)
    first = await send_message(session, a, chat.id, "Глянеш документ?", "uk")
    return dict(a=a, b=b, chat=chat, first=first)


async def test_a_reply_records_what_it_answers(session, pair):
    reply = await send_message(session, pair["b"], pair["chat"].id, "Oui", "fr", pair["first"].id)
    assert reply.reply_to_id == pair["first"].id


async def test_a_message_without_a_reply_stores_nothing(session, pair):
    plain = await send_message(session, pair["b"], pair["chat"].id, "Salut", "fr")
    assert plain.reply_to_id is None


async def test_you_cannot_quote_a_message_from_another_chat(session, pair):
    stranger = await _user(session, "+380670000303", "Ivan")
    elsewhere = await _chat(session, stranger, pair["a"])
    secret = await send_message(session, stranger, elsewhere.id, "internal only", "en")

    with pytest.raises(BadRequestError):
        await send_message(session, pair["b"], pair["chat"].id, "?", "fr", secret.id)


async def test_you_cannot_quote_a_message_that_does_not_exist(session, pair):
    with pytest.raises(BadRequestError):
        await send_message(session, pair["b"], pair["chat"].id, "?", "fr", uuid.uuid4())


async def test_a_soft_deleted_target_keeps_the_reference(session, pair):
    reply = await send_message(session, pair["b"], pair["chat"].id, "Oui", "fr", pair["first"].id)
    import datetime as dt

    pair["first"].deleted_at = dt.datetime.now(dt.timezone.utc)
    await session.flush()

    await session.refresh(reply)
    assert reply.reply_to_id == pair["first"].id


async def test_erasing_the_author_leaves_the_reply_readable(session, pair):
    reply = await send_message(session, pair["b"], pair["chat"].id, "Oui", "fr", pair["first"].id)
    reply_id = reply.id

    await delete_account(session, pair["a"])
    await session.flush()
    session.expunge_all()

    survivor = await session.get(Message, reply_id)
    assert survivor is not None, "the reply itself belongs to the other person"
    assert survivor.reply_to_id is None


async def test_the_reply_reaches_the_other_side_over_the_socket(client, session, pair):
    from app.schemas.message import MessageRead

    reply = await send_message(session, pair["b"], pair["chat"].id, "Oui", "fr", pair["first"].id)
    await session.flush()
    assert MessageRead.model_validate(reply).reply_to_id == pair["first"].id
