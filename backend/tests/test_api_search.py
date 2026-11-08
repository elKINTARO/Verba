import uuid

from app.api import deps
from app.models import User
from app.services import chat as chat_service

from conftest import signup


async def _chat_with(client, auth, other_id: str) -> str:
    return (await client.post("/api/chats", json={"user_id": other_id}, headers=auth)).json()["id"]


async def _say(session, chat_id: str, sender_id: str, text: str) -> None:
    sender = await session.get(User, uuid.UUID(sender_id))
    await chat_service.send_message(session, sender, uuid.UUID(chat_id), text, "uk")


async def test_the_endpoint_returns_what_i_wrote(client, session):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = await _chat_with(client, a_auth, b_id)
    await _say(session, chat_id, a_id, "рахунок на оплату")

    r = await client.get("/api/chats/search", params={"q": "рахунок"}, headers=a_auth)

    assert r.status_code == 200
    hits = r.json()["messages"]
    assert [h["text"] for h in hits] == ["рахунок на оплату"]
    assert hits[0]["chat_id"] == chat_id
    assert hits[0]["created_at"]


async def test_search_needs_a_token(client):
    assert (await client.get("/api/chats/search", params={"q": "рахунок"})).status_code == 401


async def test_a_one_letter_query_is_rejected_rather_than_scanning_everything(client):
    _, auth = await signup(client)

    assert (await client.get("/api/chats/search", params={"q": "р"}, headers=auth)).status_code == 422


async def test_a_query_longer_than_the_field_allows_is_rejected(client):
    _, auth = await signup(client)

    assert (
        await client.get("/api/chats/search", params={"q": "a" * 200}, headers=auth)
    ).status_code == 200
    assert (
        await client.get("/api/chats/search", params={"q": "a" * 201}, headers=auth)
    ).status_code == 422


async def test_i_cannot_reach_a_conversation_i_am_not_part_of(client, session):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = await _chat_with(client, a_auth, b_id)
    await _say(session, chat_id, a_id, "внутрішній пароль до сейфа")

    _, outsider = await signup(client)
    r = await client.get("/api/chats/search", params={"q": "сейфа"}, headers=outsider)

    assert r.status_code == 200
    assert r.json()["messages"] == []


async def test_a_full_result_list_is_not_flagged_as_cut_short(client, session):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = await _chat_with(client, a_auth, b_id)
    await _say(session, chat_id, a_id, "рахунок на оплату")

    body = (await client.get("/api/chats/search", params={"q": "рахунок"}, headers=a_auth)).json()

    assert body["truncated"] is False


async def test_a_cut_off_result_list_says_so(client, session):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = await _chat_with(client, a_auth, b_id)
    for i in range(3):
        await _say(session, chat_id, a_id, f"рахунок {i}")

    body = (
        await client.get(
            "/api/chats/search", params={"q": "рахунок", "limit": 2}, headers=a_auth
        )
    ).json()

    assert len(body["messages"]) == 2
    assert body["truncated"] is True


async def test_the_endpoint_itself_stops_a_client_hammering_it(client, monkeypatch):
    monkeypatch.setattr(deps, "SEARCH_MAX", 2)
    _, auth = await signup(client)

    for _ in range(2):
        assert (
            await client.get("/api/chats/search", params={"q": "рахунок"}, headers=auth)
        ).status_code == 200

    blocked = await client.get("/api/chats/search", params={"q": "рахунок"}, headers=auth)
    assert blocked.status_code == 429
