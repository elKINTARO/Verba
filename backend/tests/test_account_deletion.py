import uuid

import pytest
from sqlalchemy import func, select

from app.core.redis import redis_client
from app.models import Chat, ChatMember, Device, Message, MessageTranslation, User
from app.services.users import delete_account


async def _user(session, phone, name, lang):
    user = User(phone=phone, display_name=name, reading_language=lang)
    session.add(user)
    await session.flush()
    return user


async def _chat_with(session, *users):
    chat = Chat(type="direct")
    session.add(chat)
    await session.flush()
    for user in users:
        session.add(ChatMember(chat_id=chat.id, user_id=user.id, role="member"))
    await session.flush()
    return chat


async def _message(session, chat, sender, text, lang):
    msg = Message(
        chat_id=chat.id, sender_id=sender.id, original_text=text, source_lang=lang, style="auto"
    )
    session.add(msg)
    await session.flush()
    session.add(
        MessageTranslation(
            message_id=msg.id,
            target_lang="fr",
            translated_text="…",
            provider="mock",
            model="m",
            input_tokens=1,
            output_tokens=1,
            cached=False,
        )
    )
    await session.flush()
    return msg


@pytest.fixture
async def pair(session):
    leaving = await _user(session, "+380670000201", "Pierre", "fr")
    staying = await _user(session, "+380670000202", "Olena", "uk")
    chat = await _chat_with(session, leaving, staying)
    theirs = await _message(session, chat, leaving, "Oui, je regarde ça ce soir.", "fr")
    hers = await _message(session, chat, staying, "Привіт! Глянеш документ?", "uk")
    session.add(Device(user_id=leaving.id, push_token="ExponentPushToken[gone]", platform="ios"))
    await session.flush()
    return dict(leaving=leaving, staying=staying, chat=chat, theirs=theirs, hers=hers)


async def test_the_departing_user_and_their_messages_are_gone(session, pair):
    await delete_account(session, pair["leaving"])
    await session.flush()

    assert await session.get(User, pair["leaving"].id) is None
    assert await session.get(Message, pair["theirs"].id) is None
    left = await session.scalar(
        select(func.count()).select_from(MessageTranslation).where(
            MessageTranslation.message_id == pair["theirs"].id
        )
    )
    assert left == 0, "translations must not outlive the message they belong to"


async def test_the_other_person_keeps_their_own_messages(session, pair):
    await delete_account(session, pair["leaving"])
    await session.flush()

    survivor = await session.get(Message, pair["hers"].id)
    assert survivor is not None
    assert survivor.original_text == "Привіт! Глянеш документ?"
    assert await session.get(User, pair["staying"].id) is not None


async def test_the_conversation_survives_with_one_member(session, pair):
    await delete_account(session, pair["leaving"])
    await session.flush()

    chat = await session.get(Chat, pair["chat"].id)
    assert chat is not None, "deleting the chat would destroy the other side's messages"
    members = list(
        await session.scalars(select(ChatMember).where(ChatMember.chat_id == chat.id))
    )
    assert [m.user_id for m in members] == [pair["staying"].id]


async def test_devices_go_so_no_push_is_ever_sent_again(session, pair):
    await delete_account(session, pair["leaving"])
    await session.flush()

    remaining = await session.scalar(
        select(func.count()).select_from(Device).where(Device.user_id == pair["leaving"].id)
    )
    assert remaining == 0


async def test_a_deleted_user_can_no_longer_be_found_by_number(session, pair):
    from app.services.contacts import find_by_phone

    number = pair["leaving"].phone
    await delete_account(session, pair["leaving"])
    await session.flush()

    found = await find_by_phone(session, pair["staying"].id, number)
    assert found == []


async def test_a_chat_left_empty_by_the_last_member_is_removed(session):
    alone = await _user(session, "+380670000203", "Solo", "en")
    chat = await _chat_with(session, alone)

    await delete_account(session, alone)
    await session.flush()

    assert await session.get(Chat, chat.id) is None, "an ownerless chat would linger forever"


async def test_presence_and_the_one_time_code_are_forgotten(session, pair):
    leaving = pair["leaving"]
    await redis_client.zadd(f"presence:conns:{leaving.id}", {"conn-1": 1.0})
    await redis_client.set(f"otp:code:{leaving.phone}", "hashed")
    await redis_client.set(f"otp:sends:{leaving.phone}", "3")

    await delete_account(session, leaving)
    await session.flush()

    assert await redis_client.exists(f"presence:conns:{leaving.id}") == 0
    assert await redis_client.exists(f"otp:code:{leaving.phone}") == 0
    assert await redis_client.exists(f"otp:sends:{leaving.phone}") == 0


async def test_partners_are_returned_so_their_clients_can_be_told(session, pair):
    partners, _keys = await delete_account(session, pair["leaving"])
    assert partners == {pair["staying"].id}


async def test_deleting_an_account_leaves_strangers_alone(session, pair):
    stranger = await _user(session, "+380670000204", "Ivan", "en")
    other_chat = await _chat_with(session, stranger, pair["staying"])
    theirs = await _message(session, other_chat, stranger, "Hello there", "en")

    await delete_account(session, pair["leaving"])
    await session.flush()

    assert await session.get(User, stranger.id) is not None
    assert await session.get(Message, theirs.id) is not None
    assert await session.get(Chat, other_chat.id) is not None


async def test_the_endpoint_deletes_only_the_caller(client, session):
    """Identity comes from the token. There is no user id in the request at all,
    so the endpoint cannot be aimed at anyone else."""
    from app.api.deps import get_current_user
    from app.main import app

    victim = await _user(session, "+380670000205", "Victim", "en")
    caller = await _user(session, "+380670000206", "Caller", "uk")
    await _chat_with(session, victim, caller)

    app.dependency_overrides[get_current_user] = lambda: caller
    try:
        r = await client.request("DELETE", "/api/users/me")
        assert r.status_code == 204, r.text
    finally:
        app.dependency_overrides.pop(get_current_user, None)

    assert await session.get(User, victim.id) is not None
    session.expunge_all()
    assert await session.get(User, caller.id) is None


async def test_deleting_requires_a_token(client):
    r = await client.request("DELETE", "/api/users/me")
    assert r.status_code == 401
