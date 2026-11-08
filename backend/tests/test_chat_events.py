import uuid

import pytest

from app.models import ChatEvent

from conftest import signup


async def _direct_chat(client, auth, other_id):
    return (await client.post("/api/chats", json={"user_id": other_id}, headers=auth)).json()["id"]


async def _events(client, auth, chat_id):
    r = await client.get(f"/api/chats/{chat_id}/messages", headers=auth)
    return r.json()["events"]


async def test_changing_reading_language_tells_nobody_in_any_chat(client):
    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    c_id, _ = await signup(client)
    ab = await _direct_chat(client, a_auth, b_id)
    bc = await _direct_chat(client, b_auth, c_id)

    r = await client.patch("/api/users/me", json={"reading_language": "fr"}, headers=b_auth)
    assert r.status_code == 200 and r.json()["reading_language"] == "fr"

    for auth, chat_id in ((a_auth, ab), (b_auth, ab), (b_auth, bc)):
        assert await _events(client, auth, chat_id) == []


async def test_a_language_line_written_before_stays_out_of_history(client, session):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = await _direct_chat(client, a_auth, b_id)
    session.add(
        ChatEvent(
            chat_id=uuid.UUID(chat_id), actor_id=uuid.UUID(b_id), kind="reading_language_changed", lang="fr"
        )
    )
    await session.commit()

    assert await _events(client, a_auth, chat_id) == []


async def test_a_non_member_cannot_read_the_events(client):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    _, outsider = await signup(client)
    chat_id = await _direct_chat(client, a_auth, b_id)

    r = await client.get(f"/api/chats/{chat_id}/messages", headers=outsider)
    assert r.status_code in (403, 404)


async def test_profile_updates_are_rate_limited(client, session):
    from app.api.deps import PROFILE_UPDATE_MAX
    from app.core.redis import redis_client

    _, auth = await signup(client)
    user_id = (await client.get("/api/users/me", headers=auth)).json()["id"]
    await redis_client.delete(f"rl:profile:{user_id}")

    codes = []
    for i in range(PROFILE_UPDATE_MAX + 3):
        lang = "uk" if i % 2 else "en"
        r = await client.patch("/api/users/me", json={"reading_language": lang}, headers=auth)
        codes.append(r.status_code)

    assert codes.count(200) == PROFILE_UPDATE_MAX
    assert codes.count(429) == 3, f"expected throttling, got {codes}"
    await redis_client.delete(f"rl:profile:{user_id}")


async def test_a_dead_socket_does_not_fail_the_save(client, monkeypatch):
    from app.services.presence import hub

    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    chat_id = await _direct_chat(client, a_auth, b_id)

    async def explode(*args, **kwargs):
        raise RuntimeError("redis is down")

    monkeypatch.setattr(hub, "send_to_users", explode)

    r = await client.patch(
        "/api/users/me",
        json={"display_name": "Renamed", "reading_language": "nl"},
        headers=b_auth,
    )

    assert r.status_code == 200
    assert r.json()["display_name"] == "Renamed"
    assert r.json()["reading_language"] == "nl"
