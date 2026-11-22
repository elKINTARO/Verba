import datetime as dt
import itertools
import uuid

from app.models import Message, MessageTranslation, User
from app.services import chat as chat_service

from conftest import signup


async def test_open_direct_chat_is_idempotent(client):
    _, a_auth = await signup(client)
    b_id, _ = await signup(client)

    r1 = await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)
    assert r1.status_code == 201
    assert len(r1.json()["participants"]) == 2
    chat_id = r1.json()["id"]

    r2 = await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)
    assert r2.status_code == 201
    assert r2.json()["id"] == chat_id


async def test_direct_key_is_order_independent():
    a, b = uuid.uuid4(), uuid.uuid4()
    assert chat_service._direct_key(a, b) == chat_service._direct_key(b, a)


async def test_losing_the_race_returns_the_winners_chat(client, monkeypatch):
    _, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    chat_id = (await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)).json()["id"]

    real_find = chat_service._find_direct_chat
    calls = []

    async def find_blind_once(session, key):
        calls.append(key)
        return None if len(calls) == 1 else await real_find(session, key)

    monkeypatch.setattr(chat_service, "_find_direct_chat", find_blind_once)

    r = await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)
    assert r.status_code == 201
    assert r.json()["id"] == chat_id
    assert len(calls) == 2

    assert len((await client.get("/api/chats", headers=a_auth)).json()) == 1
    assert len((await client.get("/api/chats", headers=b_auth)).json()) == 1


async def test_self_chat_rejected(client):
    a_id, a_auth = await signup(client)
    r = await client.post("/api/chats", json={"user_id": a_id}, headers=a_auth)
    assert r.status_code == 400


async def test_unread_count_and_read(client, session):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = (await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)).json()["id"]

    session.add(
        Message(
            chat_id=uuid.UUID(chat_id),
            sender_id=uuid.UUID(b_id),
            source_lang="en",
            original_text="hi A",
        )
    )
    await session.flush()

    chats = (await client.get("/api/chats", headers=a_auth)).json()
    assert chats[0]["unread_count"] == 1
    assert chats[0]["last_message"]["original_text"] == "hi A"
    assert len(chats[0]["participants"]) == 2

    msgs = (await client.get(f"/api/chats/{chat_id}/messages", headers=a_auth)).json()
    assert len(msgs["messages"]) == 1
    assert msgs["messages"][0]["original_text"] == "hi A"
    assert msgs["messages"][0]["sender_id"] == b_id

    assert (await client.post(f"/api/chats/{chat_id}/read", headers=a_auth)).status_code == 204
    chats2 = (await client.get("/api/chats", headers=a_auth)).json()
    assert chats2[0]["unread_count"] == 0


async def test_history_carries_the_readers_translation_only(client, session):
    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    await client.patch("/api/users/me", json={"reading_language": "uk"}, headers=a_auth)
    await client.patch("/api/users/me", json={"reading_language": "fr"}, headers=b_auth)
    chat_id = (await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)).json()["id"]

    msg = Message(
        chat_id=uuid.UUID(chat_id),
        sender_id=uuid.UUID(a_id),
        source_lang="uk",
        original_text="Привіт",
    )
    session.add(msg)
    await session.flush()
    session.add(
        MessageTranslation(
            message_id=msg.id,
            target_lang="fr",
            translated_text="Salut",
            provider="mock",
            model="mock-1",
            input_tokens=1,
            output_tokens=1,
        )
    )
    await session.flush()

    for_b = (await client.get(f"/api/chats/{chat_id}/messages", headers=b_auth)).json()["messages"][0]
    assert for_b["original_text"] == "Привіт"
    assert for_b["translated_text"] == "Salut"  # B reads fr

    for_a = (await client.get(f"/api/chats/{chat_id}/messages", headers=a_auth)).json()["messages"][0]
    assert for_a["translated_text"] is None  # A reads uk — nothing to translate


async def test_chat_list_previews_the_last_message_in_the_readers_language(client, session):
    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    await client.patch("/api/users/me", json={"reading_language": "uk"}, headers=a_auth)
    await client.patch("/api/users/me", json={"reading_language": "fr"}, headers=b_auth)
    chat_id = (await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)).json()["id"]

    msg = Message(
        chat_id=uuid.UUID(chat_id), sender_id=uuid.UUID(a_id), source_lang="uk", original_text="Привіт"
    )
    session.add(msg)
    await session.flush()

    before = (await client.get("/api/chats", headers=b_auth)).json()[0]["last_message"]
    assert before["original_text"] == "Привіт"
    assert before["translated_text"] is None

    for lang, text in (("fr", "Salut"), ("de", "Hallo")):
        session.add(
            MessageTranslation(
                message_id=msg.id,
                target_lang=lang,
                translated_text=text,
                provider="mock",
                model="mock-1",
            )
        )
    await session.flush()

    for_b = (await client.get("/api/chats", headers=b_auth)).json()[0]["last_message"]
    assert for_b["original_text"] == "Привіт"
    assert for_b["translated_text"] == "Salut"

    for_a = (await client.get("/api/chats", headers=a_auth)).json()[0]["last_message"]
    assert for_a["translated_text"] is None


async def test_style_preference_is_per_member_and_stamps_new_messages(client, session):
    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    chat_id = (await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)).json()["id"]

    assert (await client.get("/api/chats", headers=a_auth)).json()[0]["style_preference"] == "auto"

    r = await client.patch(
        f"/api/chats/{chat_id}/style", json={"style_preference": "business"}, headers=a_auth
    )
    assert r.status_code == 200 and r.json()["style_preference"] == "business"

    assert (await client.get("/api/chats", headers=a_auth)).json()[0]["style_preference"] == "business"
    assert (await client.get("/api/chats", headers=b_auth)).json()[0]["style_preference"] == "auto"

    sender = await session.get(User, uuid.UUID(a_id))
    msg = await chat_service.send_message(
        session, sender, uuid.UUID(chat_id), "ok", "en"
    )
    assert msg.style == "business"


_tick = itertools.count()


async def _seed_message(session, chat_id, sender_id, text="Привіт", *, tied=False):
    stamp = None if tied else dt.datetime.now(dt.timezone.utc) + dt.timedelta(
        microseconds=next(_tick)
    )
    msg = Message(
        chat_id=uuid.UUID(chat_id),
        sender_id=uuid.UUID(sender_id),
        source_lang="uk",
        original_text=text,
        **({} if stamp is None else {"created_at": stamp}),
    )
    session.add(msg)
    await session.flush()
    return msg


async def test_delete_for_me_hides_it_from_me_only(client, session):
    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    chat_id = (await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)).json()["id"]
    msg = await _seed_message(session, chat_id, a_id)

    r = await client.delete(f"/api/chats/{chat_id}/messages/{msg.id}?scope=me", headers=a_auth)
    assert r.status_code == 204

    mine = (await client.get(f"/api/chats/{chat_id}/messages", headers=a_auth)).json()["messages"]
    theirs = (await client.get(f"/api/chats/{chat_id}/messages", headers=b_auth)).json()["messages"]
    assert mine == []
    assert len(theirs) == 1
    assert theirs[0]["original_text"] == "Привіт"

    again = await client.delete(f"/api/chats/{chat_id}/messages/{msg.id}?scope=me", headers=a_auth)
    assert again.status_code == 204


async def test_delete_for_me_also_clears_the_preview_and_the_badge(client, session):
    """M6: history, chat-list preview and the unread badge must agree."""
    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    chat_id = (await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)).json()["id"]
    old = await _seed_message(session, chat_id, a_id, text="старе")
    newest = await _seed_message(session, chat_id, a_id, text="найновіше")
    newest_id = newest.id

    before = (await client.get("/api/chats", headers=b_auth)).json()[0]
    assert before["unread_count"] == 2
    assert before["last_message"]["original_text"] == "найновіше"

    assert (
        await client.delete(f"/api/chats/{chat_id}/messages/{newest_id}?scope=me", headers=b_auth)
    ).status_code == 204

    after = (await client.get("/api/chats", headers=b_auth)).json()[0]
    history = (await client.get(f"/api/chats/{chat_id}/messages", headers=b_auth)).json()["messages"]
    ids = [m["id"] for m in history]

    assert str(newest_id) not in ids
    assert after["last_message"]["original_text"] == "старе"
    assert after["unread_count"] == 1

    for_a = (await client.get("/api/chats", headers=a_auth)).json()[0]
    assert for_a["last_message"]["original_text"] == "найновіше"


async def test_the_preview_and_the_history_name_the_same_last_message(client, session):
    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    chat_id = (await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)).json()["id"]
    for n in range(20):
        await _seed_message(session, chat_id, a_id, text=f"повідомлення {n}", tied=True)

    preview = (await client.get("/api/chats", headers=b_auth)).json()[0]["last_message"]
    history = (await client.get(f"/api/chats/{chat_id}/messages", headers=b_auth)).json()

    assert preview["id"] == history["messages"][0]["id"]


async def test_tombstones_do_not_count_as_unread(client, session):
    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    chat_id = (await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)).json()["id"]
    msg = await _seed_message(session, chat_id, a_id, text="буде видалено")
    mid = msg.id

    assert (await client.get("/api/chats", headers=b_auth)).json()[0]["unread_count"] == 1
    await client.delete(f"/api/chats/{chat_id}/messages/{mid}?scope=everyone", headers=a_auth)
    assert (await client.get("/api/chats", headers=b_auth)).json()[0]["unread_count"] == 0


async def test_translation_requests_are_rate_limited(client, session):
    """M4: each accepted request can become a paid provider call."""
    from app.api.deps import TRANSLATE_REQUEST_MAX
    from app.core.redis import redis_client

    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    await redis_client.delete(f"rl:translate:{b_id}")
    chat_id = (await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)).json()["id"]
    msg = await _seed_message(session, chat_id, a_id)
    mid = msg.id

    codes = []
    for _ in range(TRANSLATE_REQUEST_MAX + 5):
        r = await client.post(f"/api/chats/{chat_id}/messages/{mid}/translate", headers=b_auth)
        codes.append(r.status_code)

    assert codes.count(202) == TRANSLATE_REQUEST_MAX
    assert codes.count(429) == 5, f"expected throttling, got {codes}"
    await redis_client.delete(f"rl:translate:{b_id}")


async def test_delete_for_everyone_wipes_content_and_leaves_a_tombstone(client, session):
    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    await client.patch("/api/users/me", json={"reading_language": "fr"}, headers=b_auth)
    chat_id = (await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)).json()["id"]
    msg = await _seed_message(session, chat_id, a_id)
    session.add(
        MessageTranslation(
            message_id=msg.id,
            target_lang="fr",
            translated_text="Salut",
            provider="mock",
            model="mock-1",
            input_tokens=1,
            output_tokens=1,
        )
    )
    await session.flush()

    r = await client.delete(f"/api/chats/{chat_id}/messages/{msg.id}?scope=everyone", headers=a_auth)
    assert r.status_code == 204

    for auth in (a_auth, b_auth):
        rows = (await client.get(f"/api/chats/{chat_id}/messages", headers=auth)).json()["messages"]
        assert len(rows) == 1
        assert rows[0]["deleted_at"] is not None
        assert rows[0]["original_text"] == ""
        assert rows[0]["translated_text"] is None


async def test_only_the_author_can_delete_for_everyone(client, session):
    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    chat_id = (await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)).json()["id"]
    msg = await _seed_message(session, chat_id, a_id)

    r = await client.delete(f"/api/chats/{chat_id}/messages/{msg.id}?scope=everyone", headers=b_auth)
    assert r.status_code == 403
    still = (await client.get(f"/api/chats/{chat_id}/messages", headers=b_auth)).json()["messages"]
    assert still[0]["original_text"] == "Привіт"

    assert (
        await client.delete(f"/api/chats/{chat_id}/messages/{msg.id}?scope=me", headers=b_auth)
    ).status_code == 204


async def test_delete_rejects_outsiders_and_bad_scope(client, session):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    _, c_auth = await signup(client)
    chat_id = (await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)).json()["id"]
    msg = await _seed_message(session, chat_id, a_id)

    r = await client.delete(f"/api/chats/{chat_id}/messages/{msg.id}?scope=me", headers=c_auth)
    assert r.status_code == 404

    bad = await client.delete(f"/api/chats/{chat_id}/messages/{msg.id}?scope=nuke", headers=a_auth)
    assert bad.status_code == 422


async def test_request_translation_queues_the_message(client, session):
    from app.core.redis import redis_client
    from app.services.queue import TRANSLATION_QUEUE

    await redis_client.delete(TRANSLATION_QUEUE)

    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    chat_id = (await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)).json()["id"]
    msg = Message(
        chat_id=uuid.UUID(chat_id),
        sender_id=uuid.UUID(a_id),
        source_lang="uk",
        original_text="Привіт",
    )
    session.add(msg)
    await session.flush()
    mid = msg.id

    r = await client.post(f"/api/chats/{chat_id}/messages/{mid}/translate", headers=b_auth)
    assert r.status_code == 202
    assert await redis_client.lrange(TRANSLATION_QUEUE, 0, -1) == [str(mid)]

    _, c_auth = await signup(client)
    r2 = await client.post(f"/api/chats/{chat_id}/messages/{mid}/translate", headers=c_auth)
    assert r2.status_code == 404
    assert len(await redis_client.lrange(TRANSLATION_QUEUE, 0, -1)) == 1

    await client.delete(f"/api/chats/{chat_id}/messages/{mid}?scope=everyone", headers=a_auth)
    before = len(await redis_client.lrange(TRANSLATION_QUEUE, 0, -1))
    r_deleted = await client.post(f"/api/chats/{chat_id}/messages/{mid}/translate", headers=b_auth)
    assert r_deleted.status_code == 404
    assert len(await redis_client.lrange(TRANSLATION_QUEUE, 0, -1)) == before

    r3 = await client.post(
        f"/api/chats/{chat_id}/messages/{uuid.uuid4()}/translate", headers=b_auth
    )
    assert r3.status_code == 404
    await redis_client.delete(TRANSLATION_QUEUE)


async def test_a_photo_with_no_caption_cannot_be_asked_for_a_translation(client, session):
    from app.core.redis import redis_client
    from app.services.queue import TRANSLATION_QUEUE

    await redis_client.delete(TRANSLATION_QUEUE)
    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    chat_id = (await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)).json()["id"]
    photo = Message(
        chat_id=uuid.UUID(chat_id), sender_id=uuid.UUID(a_id), source_lang="uk", original_text=""
    )
    session.add(photo)
    await session.flush()

    answered = await client.post(
        f"/api/chats/{chat_id}/messages/{photo.id}/translate", headers=b_auth
    )

    assert answered.status_code == 202, "the reader is not told our queue refused them"
    assert await redis_client.lrange(TRANSLATION_QUEUE, 0, -1) == []
    await redis_client.delete(TRANSLATION_QUEUE)


async def test_translation_switch_is_per_member_and_does_not_touch_anyone_else(client):
    _, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    chat_id = (await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)).json()["id"]

    for auth in (a_auth, b_auth):
        chats = (await client.get("/api/chats", headers=auth)).json()
        assert chats[0]["realtime_translation_enabled"] is True, "on until someone turns it off"

    r = await client.patch(
        f"/api/chats/{chat_id}/translation",
        json={"realtime_translation_enabled": False},
        headers=a_auth,
    )
    assert r.status_code == 200 and r.json()["realtime_translation_enabled"] is False

    a_chat = (await client.get("/api/chats", headers=a_auth)).json()[0]
    b_chat = (await client.get("/api/chats", headers=b_auth)).json()[0]
    assert a_chat["realtime_translation_enabled"] is False
    assert b_chat["realtime_translation_enabled"] is True


async def test_translation_switch_requires_membership(client):
    _, a_auth = await signup(client)
    b_id, _ = await signup(client)
    _, c_auth = await signup(client)
    chat_id = (await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)).json()["id"]

    r = await client.patch(
        f"/api/chats/{chat_id}/translation",
        json={"realtime_translation_enabled": False},
        headers=c_auth,
    )
    assert r.status_code == 404


async def test_translation_switch_leaves_the_translation_itself_alone(client, session):
    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    await client.patch("/api/users/me", json={"reading_language": "uk"}, headers=a_auth)
    await client.patch("/api/users/me", json={"reading_language": "en"}, headers=b_auth)
    chat_id = (await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)).json()["id"]
    await client.patch(
        f"/api/chats/{chat_id}/translation",
        json={"realtime_translation_enabled": False},
        headers=b_auth,
    )

    msg = Message(
        chat_id=uuid.UUID(chat_id),
        sender_id=uuid.UUID(a_id),
        source_lang="uk",
        original_text="Привіт",
    )
    session.add(msg)
    await session.flush()
    session.add(
        MessageTranslation(
            message_id=msg.id,
            target_lang="en",
            translated_text="Hi",
            provider="mock",
            model="mock-1",
            input_tokens=1,
            output_tokens=1,
        )
    )
    await session.flush()

    for_b = (
        await client.get(f"/api/chats/{chat_id}/messages", headers=b_auth)
    ).json()["messages"][0]
    assert for_b["translated_text"] == "Hi", "the server still hands it over; the client hides it"


async def test_style_preference_rejects_unknown_value(client):
    _, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = (await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)).json()["id"]

    r = await client.patch(
        f"/api/chats/{chat_id}/style", json={"style_preference": "shouty"}, headers=a_auth
    )
    assert r.status_code == 422


async def test_style_preference_requires_membership(client):
    _, a_auth = await signup(client)
    b_id, _ = await signup(client)
    _, c_auth = await signup(client)
    chat_id = (await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)).json()["id"]

    r = await client.patch(
        f"/api/chats/{chat_id}/style", json={"style_preference": "casual"}, headers=c_auth
    )
    assert r.status_code == 404


async def test_messages_requires_membership(client):
    _, a_auth = await signup(client)
    b_id, _ = await signup(client)
    _, c_auth = await signup(client)
    chat_id = (await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)).json()["id"]

    r = await client.get(f"/api/chats/{chat_id}/messages", headers=c_auth)
    assert r.status_code == 404


async def test_history_reports_a_translation_in_flight(client, session):
    from app.services.queue import TRANSLATION_QUEUE, clear_translation_pending
    from app.core.redis import redis_client

    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    await client.patch("/api/users/me", json={"reading_language": "fr"}, headers=b_auth)
    chat_id = (await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)).json()["id"]
    msg = await _seed_message(session, chat_id, a_id)
    mid = str(msg.id)

    async def history():
        rows = (await client.get(f"/api/chats/{chat_id}/messages", headers=b_auth)).json()["messages"]
        return next(m for m in rows if m["id"] == mid)

    await clear_translation_pending(msg.id)
    assert (await history())["translation_pending"] is False

    r = await client.post(f"/api/chats/{chat_id}/messages/{mid}/translate", headers=b_auth)
    assert r.status_code == 202
    assert (await history())["translation_pending"] is True

    await clear_translation_pending(msg.id)
    assert (await history())["translation_pending"] is False
    await redis_client.delete(TRANSLATION_QUEUE, f"rl:translate:{b_id}")


async def test_a_second_translate_request_does_not_queue_a_second_job(client, session):
    from app.services.queue import TRANSLATION_QUEUE, clear_translation_pending
    from app.core.redis import redis_client

    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    chat_id = (await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)).json()["id"]
    msg = await _seed_message(session, chat_id, a_id)
    mid = str(msg.id)
    await clear_translation_pending(msg.id)
    await redis_client.delete(TRANSLATION_QUEUE, f"rl:translate:{b_id}")

    for _ in range(5):
        r = await client.post(f"/api/chats/{chat_id}/messages/{mid}/translate", headers=b_auth)
        assert r.status_code == 202

    queued = await redis_client.lrange(TRANSLATION_QUEUE, 0, -1)
    assert queued.count(mid) == 1, f"{queued.count(mid)} jobs queued for one message"

    await clear_translation_pending(msg.id)
    await client.post(f"/api/chats/{chat_id}/messages/{mid}/translate", headers=b_auth)
    queued = await redis_client.lrange(TRANSLATION_QUEUE, 0, -1)
    assert queued.count(mid) == 2

    await redis_client.delete(TRANSLATION_QUEUE, f"rl:translate:{b_id}")
    await clear_translation_pending(msg.id)


async def test_reading_history_is_rate_limited_on_both_doors(client, monkeypatch):
    from app.api.routes import chats as chat_routes
    from app.core.errors import RateLimitError

    _, auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = (await client.post("/api/chats", json={"user_id": b_id}, headers=auth)).json()["id"]

    async def spent(_user_id):
        raise RateLimitError("too many requests, try again later")

    monkeypatch.setattr(chat_routes, "rate_limit_history", spent)

    assert (await client.get("/api/chats", headers=auth)).status_code == 429
    assert (await client.get(f"/api/chats/{chat_id}/messages", headers=auth)).status_code == 429


async def test_pressing_translate_with_the_switch_off_gets_that_reader_a_translation(
    client, session, monkeypatch
):
    from app.core.redis import redis_client
    from app.services.queue import TRANSLATION_QUEUE, take_askers
    from app.services.translation import worker
    from app.services.translation.factory import create_provider

    await redis_client.delete(TRANSLATION_QUEUE)
    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    await client.patch("/api/users/me", json={"reading_language": "fr"}, headers=b_auth)
    await client.patch("/api/users/me", json={"realtime_translation_enabled": False}, headers=b_auth)
    chat_id = (await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)).json()["id"]
    msg = Message(
        chat_id=uuid.UUID(chat_id), sender_id=uuid.UUID(a_id), source_lang="uk", original_text="Привіт"
    )
    session.add(msg)
    await session.commit()
    delivered: list[tuple[list, dict]] = []

    async def capture(user_ids, frame):
        delivered.append((sorted(str(u) for u in user_ids), frame))

    monkeypatch.setattr(worker.hub, "send_to_users", capture)
    monkeypatch.setattr(worker.push, "notify_offline_later", lambda *a, **k: None)

    r = await client.post(f"/api/chats/{chat_id}/messages/{msg.id}/translate", headers=b_auth)
    await worker._handle(msg.id, create_provider("mock"))

    assert r.status_code == 202
    translated = [f for ids, f in delivered if f["type"] == "message.translated"]
    assert [ids for ids, f in delivered if f["type"] == "message.translated"] == [[b_id]]
    assert translated[0]["payload"]["target_lang"] == "fr"
    assert await take_askers(msg.id) == frozenset(), "the request is used up by the job that ran"
    await redis_client.delete(TRANSLATION_QUEUE)


async def test_the_chat_list_says_what_language_the_last_message_was_written_in(client, session):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = (await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)).json()["id"]
    session.add(
        Message(
            chat_id=uuid.UUID(chat_id),
            sender_id=uuid.UUID(b_id),
            source_lang="ja",
            original_text="こんにちは",
        )
    )
    await session.flush()

    chats = (await client.get("/api/chats", headers=a_auth)).json()

    assert chats[0]["last_message"]["source_lang"] == "ja"
