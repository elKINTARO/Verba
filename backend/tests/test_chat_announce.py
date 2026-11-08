import uuid

import pytest

from app.models import Chat, ChatMember, User
from app.services import chat as chat_service
from app.services.presence import hub

from conftest import signup


@pytest.fixture
def captured_frames(monkeypatch):
    sent: list[tuple[set[str], dict]] = []

    async def fake_send(user_ids, frame):
        sent.append(({str(u) for u in user_ids}, frame))

    async def everyone_online(user_ids):
        return {str(u) for u in user_ids}

    monkeypatch.setattr(hub, "send_to_users", fake_send)
    monkeypatch.setattr(hub, "online_among", everyone_online)
    return sent


async def _chat_with_two_members(session) -> tuple[Chat, User, User]:
    a = User(display_name="A", reading_language="uk")
    b = User(display_name="B", reading_language="en")
    session.add_all([a, b])
    await session.flush()
    chat = Chat(type="direct", direct_key=f"ann-{uuid.uuid4()}")
    session.add(chat)
    await session.flush()
    session.add_all(
        [ChatMember(chat_id=chat.id, user_id=a.id), ChatMember(chat_id=chat.id, user_id=b.id)]
    )
    await session.flush()
    return chat, a, b


def _frames(sent, frame_type):
    return [(ids, f) for ids, f in sent if f["type"] == frame_type]


async def test_both_members_are_told_the_chat_exists(session, captured_frames):
    chat, a, b = await _chat_with_two_members(session)

    await chat_service.announce_chat_opened(session, chat.id)

    created = _frames(captured_frames, "chat.created")
    assert len(created) == 1
    recipients, frame = created[0]
    assert recipients == {str(a.id), str(b.id)}
    assert frame["payload"]["chat_id"] == str(chat.id)


async def test_each_member_learns_the_other_is_online(session, captured_frames):
    chat, a, b = await _chat_with_two_members(session)

    await chat_service.announce_chat_opened(session, chat.id)

    presence = _frames(captured_frames, "presence.update")
    delivered = {
        (frame["payload"]["user_id"], next(iter(recipients)))
        for recipients, frame in presence
    }
    assert (str(a.id), str(b.id)) in delivered, "B was not told about A"
    assert (str(b.id), str(a.id)) in delivered, "A was not told about B"
    assert all(frame["payload"]["status"] == "online" for _, frame in presence)


async def test_nobody_is_told_about_themselves(session, captured_frames):
    chat, a, b = await _chat_with_two_members(session)

    await chat_service.announce_chat_opened(session, chat.id)

    for recipients, frame in _frames(captured_frames, "presence.update"):
        assert frame["payload"]["user_id"] not in recipients


async def test_opening_a_chat_over_the_api_announces_it(client, session, monkeypatch):
    called: list[uuid.UUID] = []

    async def spy(_session, chat_id):
        called.append(chat_id)

    monkeypatch.setattr(chat_service, "announce_chat_opened", spy)

    _, a_auth = await signup(client)
    b_id, _ = await signup(client)
    created = await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)

    assert created.status_code == 201
    assert called == [uuid.UUID(created.json()["id"])]


async def test_reopening_an_existing_chat_announces_nothing(client, session, monkeypatch):
    calls: list[uuid.UUID] = []

    async def spy(_session, chat_id):
        calls.append(chat_id)

    monkeypatch.setattr(chat_service, "announce_chat_opened", spy)

    _, a_auth = await signup(client)
    b_id, _ = await signup(client)

    first = await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)
    second = await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)

    assert first.json()["id"] == second.json()["id"], "must stay idempotent"
    assert len(calls) == 1, "the second open re-announced an existing chat"


async def test_opening_chats_is_rate_limited(client, monkeypatch):
    from app.api import deps

    monkeypatch.setattr(deps, "OPEN_CHAT_MAX", 2)

    async def noop(_session, _chat_id):
        return None

    monkeypatch.setattr(chat_service, "announce_chat_opened", noop)

    _, a_auth = await signup(client)
    targets = [
        (await signup(client))[0] for i in range(4)
    ]

    codes = [
        (await client.post("/api/chats", json={"user_id": t}, headers=a_auth)).status_code
        for t in targets
    ]

    assert codes[:2] == [201, 201], f"a normal user was blocked too early: {codes}"
    assert 429 in codes[2:], f"the limit never engaged: {codes}"


async def test_a_fan_out_failure_does_not_fail_a_committed_write(client, monkeypatch, session):
    from sqlalchemy import select

    from app.models import Chat

    async def boom(_session, _chat_id):
        raise RuntimeError("redis is down")

    monkeypatch.setattr(chat_service, "announce_chat_opened", boom)

    _, a_auth = await signup(client)
    b_id, _ = await signup(client)

    created = await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)

    assert created.status_code == 201
    stored = await session.scalar(
        select(Chat).where(Chat.id == uuid.UUID(created.json()["id"]))
    )
    assert stored is not None, "the chat must survive the fan-out failure"
