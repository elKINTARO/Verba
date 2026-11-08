import datetime as dt
import uuid

from sqlalchemy import func, select

from app.models import Chat, ChatEvent, ChatMember, Message

from conftest import signup


async def _direct_chat(client, auth, other_id):
    return (await client.post("/api/chats", json={"user_id": other_id}, headers=auth)).json()["id"]


async def _seed(session, chat_id, sender_id, text="Привіт", at=None):
    msg = Message(
        chat_id=uuid.UUID(chat_id),
        sender_id=uuid.UUID(sender_id),
        source_lang="uk",
        original_text=text,
    )
    if at is not None:
        msg.created_at = at
    session.add(msg)
    await session.flush()
    return msg


def _ids(client_response):
    return [c["id"] for c in client_response]


async def test_delete_for_me_hides_the_chat_from_my_list_only(client, session):
    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    chat_id = await _direct_chat(client, a_auth, b_id)
    await _seed(session, chat_id, a_id)

    r = await client.delete(f"/api/chats/{chat_id}?scope=me", headers=a_auth)
    assert r.status_code == 204

    assert chat_id not in _ids((await client.get("/api/chats", headers=a_auth)).json())
    assert chat_id in _ids((await client.get("/api/chats", headers=b_auth)).json())  # untouched for B


async def test_delete_for_me_clears_my_history_but_not_theirs(client, session):
    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    chat_id = await _direct_chat(client, a_auth, b_id)
    await _seed(session, chat_id, a_id, text="старе")

    await client.delete(f"/api/chats/{chat_id}?scope=me", headers=a_auth)

    mine = (await client.get(f"/api/chats/{chat_id}/messages", headers=a_auth)).json()["messages"]
    theirs = (await client.get(f"/api/chats/{chat_id}/messages", headers=b_auth)).json()["messages"]
    assert mine == []
    assert len(theirs) == 1


async def test_a_new_message_brings_a_deleted_for_me_chat_back(client, session):
    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    chat_id = await _direct_chat(client, a_auth, b_id)
    await _seed(session, chat_id, a_id, text="давнє", at=dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc))
    await client.delete(f"/api/chats/{chat_id}?scope=me", headers=a_auth)
    assert chat_id not in _ids((await client.get("/api/chats", headers=a_auth)).json())

    await _seed(session, chat_id, b_id, text="нове", at=dt.datetime.now(dt.timezone.utc))

    listing = (await client.get("/api/chats", headers=a_auth)).json()
    row = next(c for c in listing if c["id"] == chat_id)
    assert row["last_message"]["original_text"] == "нове"
    history = (await client.get(f"/api/chats/{chat_id}/messages", headers=a_auth)).json()["messages"]
    assert [m["original_text"] for m in history] == ["нове"]


async def test_delete_for_me_is_idempotent(client, session):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = await _direct_chat(client, a_auth, b_id)
    await _seed(session, chat_id, a_id)

    for _ in range(2):
        assert (await client.delete(f"/api/chats/{chat_id}?scope=me", headers=a_auth)).status_code == 204


async def test_delete_for_both_removes_the_chat_for_everyone(client, session):
    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    chat_id = await _direct_chat(client, a_auth, b_id)
    await _seed(session, chat_id, a_id)

    r = await client.delete(f"/api/chats/{chat_id}?scope=everyone", headers=a_auth)
    assert r.status_code == 204

    assert chat_id not in _ids((await client.get("/api/chats", headers=a_auth)).json())
    assert chat_id not in _ids((await client.get("/api/chats", headers=b_auth)).json())
    assert (await client.get(f"/api/chats/{chat_id}/messages", headers=b_auth)).status_code == 404


async def test_delete_for_both_cascades_messages_and_events(client, session):
    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    chat_id = await _direct_chat(client, a_auth, b_id)
    await _seed(session, chat_id, a_id)
    cid = uuid.UUID(chat_id)
    session.add(ChatEvent(chat_id=cid, actor_id=uuid.UUID(b_id), kind="member_added", target_id=uuid.UUID(a_id)))
    await session.commit()
    assert await session.scalar(select(func.count()).select_from(ChatEvent).where(ChatEvent.chat_id == cid))

    await client.delete(f"/api/chats/{chat_id}?scope=everyone", headers=a_auth)

    assert await session.scalar(select(func.count()).select_from(Message).where(Message.chat_id == cid)) == 0
    assert await session.scalar(select(func.count()).select_from(ChatEvent).where(ChatEvent.chat_id == cid)) == 0


async def test_delete_for_both_broadcasts_to_every_member(client, session, monkeypatch):
    from app.api.routes import chats as chats_route

    sent: list = []

    async def capture(user_ids, frame):
        sent.append((set(map(str, user_ids)), frame))

    monkeypatch.setattr(chats_route.hub, "send_to_users", capture)

    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    chat_id = await _direct_chat(client, a_auth, b_id)
    await _seed(session, chat_id, a_id)
    sent.clear()

    await client.delete(f"/api/chats/{chat_id}?scope=everyone", headers=a_auth)

    assert len(sent) == 1
    recipients, frame = sent[0]
    assert recipients == {a_id, b_id}
    assert frame == {"type": "chat.deleted", "payload": {"chat_id": chat_id}}


async def test_delete_for_me_does_not_broadcast(client, session, monkeypatch):
    from app.api.routes import chats as chats_route

    sent: list = []

    async def capture(user_ids, frame):
        sent.append((user_ids, frame))

    monkeypatch.setattr(chats_route.hub, "send_to_users", capture)

    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = await _direct_chat(client, a_auth, b_id)
    await _seed(session, chat_id, a_id)
    sent.clear()

    await client.delete(f"/api/chats/{chat_id}?scope=me", headers=a_auth)
    assert sent == []


async def test_pin_lifts_the_chat_above_a_more_recently_active_one(client, session):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    c_id, _ = await signup(client)
    older = await _direct_chat(client, a_auth, b_id)
    newer = await _direct_chat(client, a_auth, c_id)
    await _seed(session, older, a_id, at=dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc))
    await _seed(session, newer, a_id, at=dt.datetime(2026, 6, 1, tzinfo=dt.timezone.utc))

    assert _ids((await client.get("/api/chats", headers=a_auth)).json())[0] == newer

    r = await client.patch(f"/api/chats/{older}/pin", json={"pinned": True}, headers=a_auth)
    assert r.status_code == 200 and r.json()["pinned"] is True

    listing = (await client.get("/api/chats", headers=a_auth)).json()
    assert _ids(listing)[0] == older              # pinned to the top
    assert next(c for c in listing if c["id"] == older)["pinned"] is True
    assert next(c for c in listing if c["id"] == newer)["pinned"] is False


async def test_pin_is_per_user(client, session):
    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    chat_id = await _direct_chat(client, a_auth, b_id)

    await client.patch(f"/api/chats/{chat_id}/pin", json={"pinned": True}, headers=a_auth)

    a_row = next(c for c in (await client.get("/api/chats", headers=a_auth)).json() if c["id"] == chat_id)
    b_row = next(c for c in (await client.get("/api/chats", headers=b_auth)).json() if c["id"] == chat_id)
    assert a_row["pinned"] is True
    assert b_row["pinned"] is False


async def test_unpin_restores_activity_order(client, session):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    c_id, _ = await signup(client)
    older = await _direct_chat(client, a_auth, b_id)
    newer = await _direct_chat(client, a_auth, c_id)
    await _seed(session, older, a_id, at=dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc))
    await _seed(session, newer, a_id, at=dt.datetime(2026, 6, 1, tzinfo=dt.timezone.utc))

    await client.patch(f"/api/chats/{older}/pin", json={"pinned": True}, headers=a_auth)
    r = await client.patch(f"/api/chats/{older}/pin", json={"pinned": False}, headers=a_auth)
    assert r.status_code == 200 and r.json()["pinned"] is False

    assert _ids((await client.get("/api/chats", headers=a_auth)).json())[0] == newer


async def test_archive_flag_is_per_user_and_survives_reload(client, session):
    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    chat_id = await _direct_chat(client, a_auth, b_id)

    def row(listing, cid=chat_id):
        return next(c for c in listing if c["id"] == cid)

    assert row((await client.get("/api/chats", headers=a_auth)).json())["archived"] is False

    r = await client.patch(f"/api/chats/{chat_id}/archive", json={"archived": True}, headers=a_auth)
    assert r.status_code == 200 and r.json()["archived"] is True

    assert row((await client.get("/api/chats", headers=a_auth)).json())["archived"] is True
    assert row((await client.get("/api/chats", headers=b_auth)).json())["archived"] is False

    r2 = await client.patch(f"/api/chats/{chat_id}/archive", json={"archived": False}, headers=a_auth)
    assert r2.status_code == 200 and r2.json()["archived"] is False
    assert row((await client.get("/api/chats", headers=a_auth)).json())["archived"] is False


async def test_archive_pin_and_hide_are_independent(client, session):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = await _direct_chat(client, a_auth, b_id)

    await client.patch(f"/api/chats/{chat_id}/pin", json={"pinned": True}, headers=a_auth)
    await client.patch(f"/api/chats/{chat_id}/archive", json={"archived": True}, headers=a_auth)

    row = next(c for c in (await client.get("/api/chats", headers=a_auth)).json() if c["id"] == chat_id)
    assert row["pinned"] is True and row["archived"] is True


async def test_delete_and_pin_require_membership(client, session):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    _, outsider = await signup(client)
    chat_id = await _direct_chat(client, a_auth, b_id)

    assert (await client.delete(f"/api/chats/{chat_id}?scope=me", headers=outsider)).status_code == 404
    assert (
        await client.delete(f"/api/chats/{chat_id}?scope=everyone", headers=outsider)
    ).status_code == 404
    assert (
        await client.patch(f"/api/chats/{chat_id}/pin", json={"pinned": True}, headers=outsider)
    ).status_code == 404
    assert (
        await client.patch(f"/api/chats/{chat_id}/archive", json={"archived": True}, headers=outsider)
    ).status_code == 404
    assert chat_id in _ids((await client.get("/api/chats", headers=a_auth)).json())


async def test_a_group_chat_cannot_be_deleted_for_everyone(client, session):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat = Chat(type="group", title="Team")
    session.add(chat)
    await session.flush()
    session.add_all(
        [
            ChatMember(chat_id=chat.id, user_id=uuid.UUID(a_id)),
            ChatMember(chat_id=chat.id, user_id=uuid.UUID(b_id)),
        ]
    )
    await session.flush()

    r = await client.delete(f"/api/chats/{chat.id}?scope=everyone", headers=a_auth)
    assert r.status_code == 403
    assert await session.get(Chat, chat.id) is not None
    assert (await client.delete(f"/api/chats/{chat.id}?scope=me", headers=a_auth)).status_code == 403


async def test_delete_chat_rejects_a_bad_scope(client, session):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = await _direct_chat(client, a_auth, b_id)

    assert (await client.delete(f"/api/chats/{chat_id}?scope=nuke", headers=a_auth)).status_code == 422
