import datetime as dt
import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.api.ws import routes as ws_routes
from app.core.errors import ForbiddenError
from app.models import User, UserBlock
from app.schemas.ws import ReactionPayload, SendMessagePayload, TypingPayload
from app.services import chat as chat_service
from app.services.presence import hub
from app.services.translation.factory import create_provider
from app.services.translation.service import translate_message

from conftest import signup


class _Socket:
    def __init__(self):
        self.frames = []

    async def send_json(self, frame):
        self.frames.append(frame)


class _CountingProvider:
    def __init__(self):
        self.calls = 0
        self.mock = create_provider("mock")

    async def translate(self, req):
        self.calls += 1
        return await self.mock.translate(req)


@pytest.fixture
def sent(monkeypatch):
    frames = []

    async def capture(user_ids, frame, *args, **kwargs):
        frames.append((set(user_ids), frame))

    monkeypatch.setattr(hub, "send_to_users", capture)
    return frames


@pytest.fixture
async def people(client, session):
    olena_id, olena = await signup(client, "Olena")
    pierre_id, pierre = await signup(client, "Pierre")
    chat = (await client.post("/api/chats", json={"user_id": pierre_id}, headers=olena)).json()
    return SimpleNamespace(
        olena_id=uuid.UUID(olena_id),
        olena=olena,
        pierre_id=uuid.UUID(pierre_id),
        pierre=pierre,
        chat_id=uuid.UUID(chat["id"]),
    )


async def _block(client, people):
    r = await client.post(f"/api/users/{people.pierre_id}/block", headers=people.olena)
    assert r.status_code == 204


async def _say(session, sender_id, chat_id, text="hello"):
    sender = await session.get(User, sender_id)
    message = await chat_service.send_message(session, sender, chat_id, text, "uk")
    await session.commit()
    return message


async def _history(client, auth, chat_id):
    r = await client.get(f"/api/chats/{chat_id}/messages", headers=auth)
    assert r.status_code == 200
    return r.json()["messages"]


async def _texts(client, auth, chat_id):
    return [m["original_text"] for m in await _history(client, auth, chat_id)]


async def _chat_in_list(client, auth, chat_id):
    chats = (await client.get("/api/chats", headers=auth)).json()
    return next(c for c in chats if c["id"] == str(chat_id))


async def test_the_blocker_cannot_write_until_they_unblock(client, session, people):
    await _block(client, people)
    olena = await session.get(User, people.olena_id)

    with pytest.raises(ForbiddenError):
        await chat_service.send_message(session, olena, people.chat_id, "hi", "uk")

    await client.delete(f"/api/users/{people.pierre_id}/block", headers=people.olena)
    await _say(session, people.olena_id, people.chat_id, "hi again")
    assert await _texts(client, people.pierre, people.chat_id) == ["hi again"]


async def test_a_blocked_persons_message_is_kept_for_them_and_never_reaches_the_blocker(
    client, session, people
):
    await _block(client, people)

    await _say(session, people.pierre_id, people.chat_id, "are you there?")

    assert await _texts(client, people.pierre, people.chat_id) == ["are you there?"]
    assert await _texts(client, people.olena, people.chat_id) == []
    assert (await _chat_in_list(client, people.olena, people.chat_id))["unread_count"] == 0


async def test_unblocking_lets_new_messages_through_and_keeps_the_old_ones_hidden(
    client, session, people
):
    await _block(client, people)
    await _say(session, people.pierre_id, people.chat_id, "while blocked")

    await client.delete(f"/api/users/{people.pierre_id}/block", headers=people.olena)
    await _say(session, people.pierre_id, people.chat_id, "after unblock")

    assert await _texts(client, people.olena, people.chat_id) == ["after unblock"]


async def test_no_translation_is_bought_for_the_blocker(client, session, people):
    await client.patch("/api/users/me", json={"reading_language": "fr"}, headers=people.olena)
    await _block(client, people)
    message = await _say(session, people.pierre_id, people.chat_id, "привіт")
    provider = _CountingProvider()

    plans = await translate_message(session, message.id, provider)

    assert provider.calls == 0
    assert plans == []


async def test_a_message_hidden_for_oneself_is_not_translated_for_them_either(
    client, session, people
):
    await client.patch("/api/users/me", json={"reading_language": "fr"}, headers=people.olena)
    message = await _say(session, people.pierre_id, people.chat_id, "привіт")
    r = await client.delete(
        f"/api/chats/{people.chat_id}/messages/{message.id}", headers=people.olena
    )
    assert r.status_code == 204
    provider = _CountingProvider()

    await translate_message(session, message.id, provider)

    assert provider.calls == 0


async def test_a_shared_group_goes_on_as_before(client, session, people):
    group = (
        await client.post(
            "/api/chats/group",
            json={"title": "Project", "user_ids": [str(people.pierre_id)]},
            headers=people.olena,
        )
    ).json()
    await _block(client, people)

    await _say(session, people.pierre_id, uuid.UUID(group["id"]), "in the group")

    assert await _texts(client, people.olena, group["id"]) == ["in the group"]


async def test_a_group_of_only_the_blocker_is_made_like_any_other_with_nobody_else_in_it(
    client, people
):
    ines_id, _ = await signup(client, "Ines")
    await _block(client, people)
    ordinary = await client.post(
        "/api/chats/group", json={"title": "Hi", "user_ids": [ines_id]}, headers=people.pierre
    )

    r = await client.post(
        "/api/chats/group",
        json={"title": "Hi", "user_ids": [str(people.olena_id)]},
        headers=people.pierre,
    )

    assert r.status_code == ordinary.status_code == 201
    assert set(r.json()) == set(ordinary.json())
    assert [p["display_name"] for p in r.json()["participants"]] == ["Pierre"]


async def test_the_blocker_is_not_told_about_a_group_they_were_picked_for(
    client, people, sent
):
    await _block(client, people)

    await client.post(
        "/api/chats/group",
        json={"title": "Hi", "user_ids": [str(people.olena_id)]},
        headers=people.pierre,
    )

    told = {i for ids, _ in sent for i in ids}
    assert people.olena_id not in told
    chats = (await client.get("/api/chats", headers=people.olena)).json()
    assert [c for c in chats if c["type"] == "group"] == []


async def test_the_blocker_is_not_told_about_being_added_to_a_group_either(
    client, people, sent
):
    ines_id, _ = await signup(client, "Ines")
    group = (
        await client.post(
            "/api/chats/group", json={"title": "Hi", "user_ids": [ines_id]}, headers=people.pierre
        )
    ).json()
    await _block(client, people)
    sent.clear()

    await client.post(
        f"/api/chats/{group['id']}/members",
        json={"user_ids": [str(people.olena_id)]},
        headers=people.pierre,
    )

    assert people.olena_id not in {i for ids, _ in sent for i in ids}
    chats = (await client.get("/api/chats", headers=people.olena)).json()
    assert [c for c in chats if c["type"] == "group"] == []


async def test_the_blocker_is_quietly_left_out_of_a_new_group(client, people):
    ines_id, _ = await signup(client, "Ines")
    await _block(client, people)

    r = await client.post(
        "/api/chats/group",
        json={"title": "Hi", "user_ids": [str(people.olena_id), ines_id]},
        headers=people.pierre,
    )

    assert r.status_code == 201
    assert {p["display_name"] for p in r.json()["participants"]} == {"Pierre", "Ines"}


async def test_adding_the_blocker_to_a_group_quietly_adds_nobody(client, people):
    ines_id, _ = await signup(client, "Ines")
    group = (
        await client.post(
            "/api/chats/group", json={"title": "Hi", "user_ids": [ines_id]}, headers=people.pierre
        )
    ).json()
    await _block(client, people)

    r = await client.post(
        f"/api/chats/{group['id']}/members",
        json={"user_ids": [str(people.olena_id)]},
        headers=people.pierre,
    )

    assert r.status_code == 201
    assert {p["display_name"] for p in r.json()["participants"]} == {"Pierre", "Ines"}


async def test_the_live_message_and_its_push_skip_the_blocker(
    client, session, people, sent, monkeypatch
):
    await _block(client, people)
    pushed = []
    monkeypatch.setattr(
        ws_routes.push, "notify_offline_later", lambda ids, *args: pushed.extend(ids)
    )

    async def nothing(*args):
        return None

    monkeypatch.setattr(ws_routes, "enqueue_translation", nothing)
    pierre = await session.get(User, people.pierre_id)
    socket = _Socket()

    await ws_routes._on_send(
        pierre,
        socket,
        SendMessagePayload(
            chat_id=people.chat_id,
            text="Are you coming to the meeting tomorrow?",
            client_msg_id="c1",
        ),
    )

    assert [f["type"] for f in socket.frames] == ["message.ack"]
    assert [ids for ids, f in sent if f["type"] == "message.new"] == [{people.pierre_id}]
    assert people.olena_id not in pushed


async def test_a_blocked_persons_voice_message_and_its_push_skip_the_blocker(
    client, session, people, sent, monkeypatch
):
    from conftest import tiny_m4a

    await _block(client, people)
    pushed = []
    monkeypatch.setattr(
        ws_routes.push, "notify_offline_later", lambda ids, *args: pushed.extend(ids)
    )

    async def nothing(*args):
        return None

    monkeypatch.setattr(ws_routes, "enqueue_translation", nothing)
    uploaded = await client.post(
        "/api/attachments",
        content=tiny_m4a(),
        headers={
            **people.pierre,
            "content-type": "audio/mp4",
            "x-file-name": "voice.m4a",
            "x-audio-duration-ms": "23400",
        },
    )
    assert uploaded.status_code == 201
    pierre = await session.get(User, people.pierre_id)
    socket = _Socket()

    await ws_routes._on_send(
        pierre,
        socket,
        SendMessagePayload(
            chat_id=people.chat_id,
            attachment_id=uuid.UUID(uploaded.json()["id"]),
            client_msg_id="v1",
        ),
    )

    assert [f["type"] for f in socket.frames] == ["message.ack"]
    assert [ids for ids, f in sent if f["type"] == "message.new"] == [{people.pierre_id}]
    assert people.olena_id not in pushed


async def test_the_blocker_is_told_why_over_the_socket_not_given_an_internal_error(
    client, session, people
):
    await _block(client, people)
    olena = await session.get(User, people.olena_id)
    socket = _Socket()

    await ws_routes._on_send(
        olena, socket, SendMessagePayload(chat_id=people.chat_id, text="hi", client_msg_id="c2")
    )

    assert socket.frames == [
        {
            "type": "error",
            "payload": {"message": "unblock this person to write to them", "client_msg_id": "c2"},
        }
    ]


async def test_typing_from_the_blocked_person_reaches_nobody(client, session, people, sent):
    pierre = await session.get(User, people.pierre_id)
    await ws_routes._on_typing(pierre, TypingPayload(chat_id=people.chat_id))
    assert [ids for ids, _ in sent] == [{people.olena_id}]

    await _block(client, people)
    sent.clear()
    await ws_routes._on_typing(pierre, TypingPayload(chat_id=people.chat_id))

    assert sent == []


async def test_a_reaction_from_the_blocked_person_stays_with_them_and_never_reaches_the_blocker(
    client, session, people, sent
):
    message = await _say(session, people.olena_id, people.chat_id, "before the block")
    await _block(client, people)
    pierre = await session.get(User, people.pierre_id)
    socket = _Socket()

    await ws_routes._on_reaction(
        pierre, socket, ReactionPayload(message_id=message.id, emoji="👍")
    )

    assert socket.frames == []
    by_viewer = {
        frozenset(ids): f["payload"]["reactions"]
        for ids, f in sent
        if f["type"] == "reaction.update"
    }
    assert by_viewer[frozenset({people.pierre_id})] == [
        {"emoji": "👍", "user_ids": [str(people.pierre_id)]}
    ]
    assert by_viewer[frozenset({people.olena_id})] == []
    [olenas] = await _history(client, people.olena, people.chat_id)
    [pierres] = await _history(client, people.pierre, people.chat_id)
    assert olenas["reactions"] == []
    assert pierres["reactions"] == [{"emoji": "👍", "user_ids": [str(people.pierre_id)]}]


async def test_the_blockers_read_marker_stops_where_they_blocked(client, session, people, sent):
    await _block(client, people)
    message = await _say(session, people.pierre_id, people.chat_id, "did you read this?")

    r = await client.post(f"/api/chats/{people.chat_id}/read", headers=people.olena)
    assert r.status_code == 204

    assert [ids for ids, f in sent if f["type"] == "chat.read"] == [set()]
    read_at = (await _chat_in_list(client, people.pierre, people.chat_id))["others_read_at"]
    assert dt.datetime.fromisoformat(read_at) < message.created_at
    blocked_at = await session.scalar(
        select(UserBlock.created_at).where(UserBlock.blocker_id == people.olena_id)
    )
    assert dt.datetime.fromisoformat(read_at) == blocked_at


async def test_an_edit_of_a_hidden_message_is_not_sent_to_the_blocker(
    client, session, people, sent
):
    await _block(client, people)
    message = await _say(session, people.pierre_id, people.chat_id, "first")

    r = await client.patch(
        f"/api/chats/{people.chat_id}/messages/{message.id}",
        json={"text": "second"},
        headers=people.pierre,
    )

    assert r.status_code == 200
    assert [ids for ids, f in sent if f["type"] == "message.edited"] == [{people.pierre_id}]


@pytest.fixture
async def strangers(client):
    olena_id, olena = await signup(client, "Olena")
    pest_id, pest = await signup(client, "Pest")
    return SimpleNamespace(
        olena_id=uuid.UUID(olena_id), olena=olena, pest_id=uuid.UUID(pest_id), pest=pest
    )


async def _open(client, opener, other_id):
    r = await client.post("/api/chats", json={"user_id": str(other_id)}, headers=opener)
    assert r.status_code == 201
    return r.json()["id"]


async def _listed(client, auth, chat_id) -> bool:
    chats = (await client.get("/api/chats", headers=auth)).json()
    return any(c["id"] == chat_id for c in chats)


async def test_a_blocked_person_opening_a_chat_leaves_nothing_in_the_blockers_list(
    client, strangers, sent
):
    await client.post(f"/api/users/{strangers.pest_id}/block", headers=strangers.olena)

    chat_id = await _open(client, strangers.pest, strangers.olena_id)

    assert not await _listed(client, strangers.olena, chat_id)
    assert await _listed(client, strangers.pest, chat_id)
    assert [f["type"] for ids, f in sent if strangers.olena_id.hex in {i.hex for i in ids}] == []


async def test_a_chat_opened_by_someone_who_is_not_blocked_is_still_announced_to_both(
    client, strangers, sent
):
    chat_id = await _open(client, strangers.pest, strangers.olena_id)

    assert await _listed(client, strangers.olena, chat_id)
    told = {i for ids, f in sent if f["type"] == "chat.created" for i in ids}
    assert told == {strangers.olena_id, strangers.pest_id}


async def test_a_chat_opened_by_a_blocked_person_reaches_the_blocker_only_after_unblocking(
    client, session, strangers
):
    await client.post(f"/api/users/{strangers.pest_id}/block", headers=strangers.olena)
    chat_id = uuid.UUID(await _open(client, strangers.pest, strangers.olena_id))
    await _say(session, strangers.pest_id, chat_id, "while blocked")

    await client.delete(f"/api/users/{strangers.pest_id}/block", headers=strangers.olena)
    assert not await _listed(client, strangers.olena, str(chat_id))
    await _say(session, strangers.pest_id, chat_id, "after unblock")

    assert await _listed(client, strangers.olena, str(chat_id))
    assert await _texts(client, strangers.olena, chat_id) == ["after unblock"]


async def test_after_unblocking_the_blocked_person_does_not_see_what_they_wrote_turn_read(
    client, session, people
):
    await _block(client, people)
    message = await _say(session, people.pierre_id, people.chat_id, "did you read this?")
    await client.post(f"/api/chats/{people.chat_id}/read", headers=people.olena)

    await client.delete(f"/api/users/{people.pierre_id}/block", headers=people.olena)

    read_at = (await _chat_in_list(client, people.pierre, people.chat_id))["others_read_at"]
    assert read_at is None or dt.datetime.fromisoformat(read_at) < message.created_at


async def test_unblocking_costs_the_blocker_no_unread_and_the_next_message_counts(
    client, session, people
):
    await _block(client, people)
    await _say(session, people.pierre_id, people.chat_id, "while blocked")
    await client.post(f"/api/chats/{people.chat_id}/read", headers=people.olena)

    await client.delete(f"/api/users/{people.pierre_id}/block", headers=people.olena)
    assert (await _chat_in_list(client, people.olena, people.chat_id))["unread_count"] == 0

    await _say(session, people.pierre_id, people.chat_id, "after unblock")
    assert (await _chat_in_list(client, people.olena, people.chat_id))["unread_count"] == 1


async def test_unblocking_leaves_a_read_marker_that_was_set_before_the_block(
    client, session, people
):
    await _say(session, people.pierre_id, people.chat_id, "before")
    await client.post(f"/api/chats/{people.chat_id}/read", headers=people.olena)
    before = (await _chat_in_list(client, people.pierre, people.chat_id))["others_read_at"]
    await _block(client, people)

    await client.delete(f"/api/users/{people.pierre_id}/block", headers=people.olena)

    after = (await _chat_in_list(client, people.pierre, people.chat_id))["others_read_at"]
    assert before is not None and after == before


@pytest.fixture
async def second_session():
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from app.core.config import settings

    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    async with async_sessionmaker(engine, expire_on_commit=False)() as other:
        yield other
        await other.rollback()
    await engine.dispose()


async def test_a_block_waits_for_a_message_that_is_being_sent_and_lets_it_through(
    client, session, people, second_session
):
    import asyncio

    from app.services import blocks as blocks_service

    sender = await session.get(User, people.pierre_id)
    message = await chat_service.send_message(session, sender, people.chat_id, "just before", "uk")

    block = asyncio.create_task(
        blocks_service.block(second_session, people.olena_id, people.pierre_id)
    )
    await asyncio.sleep(0.3)
    assert not block.done()

    await session.commit()
    await asyncio.wait_for(block, timeout=5)
    await second_session.commit()

    assert await _texts(client, people.olena, people.chat_id) == ["just before"]
    assert message is not None


async def test_a_message_that_is_being_sent_waits_for_a_block_and_is_then_hidden(
    client, session, people, second_session
):
    import asyncio

    from app.services import blocks as blocks_service

    await blocks_service.block(second_session, people.olena_id, people.pierre_id)
    sender = await session.get(User, people.pierre_id)

    send = asyncio.create_task(
        chat_service.send_message(session, sender, people.chat_id, "just after", "uk")
    )
    await asyncio.sleep(0.3)
    assert not send.done()

    await second_session.commit()
    await asyncio.wait_for(send, timeout=5)
    await session.commit()

    assert await _texts(client, people.olena, people.chat_id) == []
    assert await _texts(client, people.pierre, people.chat_id) == ["just after"]
