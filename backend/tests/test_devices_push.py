import datetime as dt
import uuid

import pytest

from sqlalchemy import select

from app.models import Device
from app.services import push

from conftest import signup


TOKEN_A = "ExponentPushToken[aaaaaaaaaaaaaaaaaaaaaa]"
TOKEN_B = "ExponentPushToken[bbbbbbbbbbbbbbbbbbbbbb]"
NO_SENDER = uuid.uuid4()


async def _device_rows(session, token):
    return (
        await session.execute(select(Device).where(Device.push_token == token))
    ).scalars().all()


async def test_register_creates_and_reregister_updates_not_duplicates(client, session):
    _, auth = await signup(client)

    for _ in range(2):
        r = await client.post(
            "/api/devices", json={"push_token": TOKEN_A, "platform": "ios"}, headers=auth
        )
        assert r.status_code == 204

    assert len(await _device_rows(session, TOKEN_A)) == 1
    await client.request("DELETE", "/api/devices", json={"push_token": TOKEN_A}, headers=auth)


async def test_a_device_that_changes_accounts_moves_to_the_new_user(client, session):
    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)

    await client.post("/api/devices", json={"push_token": TOKEN_A, "platform": "android"}, headers=a_auth)
    await client.post("/api/devices", json={"push_token": TOKEN_A, "platform": "android"}, headers=b_auth)

    rows = await _device_rows(session, TOKEN_A)
    assert len(rows) == 1
    assert str(rows[0].user_id) == b_id
    await client.request("DELETE", "/api/devices", json={"push_token": TOKEN_A}, headers=b_auth)


async def test_unregister_is_scoped_to_the_caller(client, session):
    _, a_auth = await signup(client)
    _, b_auth = await signup(client)
    await client.post("/api/devices", json={"push_token": TOKEN_A, "platform": "ios"}, headers=a_auth)

    assert (await client.request("DELETE", "/api/devices", json={"push_token": TOKEN_A}, headers=b_auth)).status_code == 204
    assert len(await _device_rows(session, TOKEN_A)) == 1

    assert (await client.request("DELETE", "/api/devices", json={"push_token": TOKEN_A}, headers=a_auth)).status_code == 204
    assert await _device_rows(session, TOKEN_A) == []


async def test_register_rejects_junk_tokens_and_requires_auth(client):
    _, auth = await signup(client)

    r = await client.post(
        "/api/devices", json={"push_token": "not-a-token", "platform": "ios"}, headers=auth
    )
    assert r.status_code == 422
    r2 = await client.post("/api/devices", json={"push_token": TOKEN_A, "platform": "ios"})
    assert r2.status_code in (401, 403)


async def test_logout_all_drops_every_device(client, session):
    _, auth = await signup(client)
    await client.post("/api/devices", json={"push_token": TOKEN_A, "platform": "ios"}, headers=auth)
    await client.post("/api/devices", json={"push_token": TOKEN_B, "platform": "android"}, headers=auth)

    r = await client.post("/api/users/me/logout-all", headers=auth)
    assert r.status_code == 204

    assert await _device_rows(session, TOKEN_A) == []
    assert await _device_rows(session, TOKEN_B) == []


async def test_device_count_is_capped_per_user(client, session):
    from app.services.devices import _MAX_DEVICES_PER_USER

    _, auth = await signup(client)
    my_id = (await client.get("/api/users/me", headers=auth)).json()["id"]
    tokens = [f"ExponentPushToken[cap-{i:03d}-0000000000]" for i in range(_MAX_DEVICES_PER_USER + 2)]
    for token in tokens:
        r = await client.post(
            "/api/devices", json={"push_token": token, "platform": "ios"}, headers=auth
        )
        assert r.status_code == 204

    rows = (
        await session.execute(
            select(Device.push_token).where(Device.user_id == uuid.UUID(my_id))
        )
    ).scalars().all()
    assert len(rows) == _MAX_DEVICES_PER_USER
    assert set(rows) == set(tokens[2:])

    await client.post("/api/users/me/logout-all", headers=auth)


async def test_push_targets_only_offline_users_with_devices(client, session, monkeypatch):
    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    c_id, c_auth = await signup(client)
    tok_b = "ExponentPushToken[push-b-token-000000000]"
    tok_c = "ExponentPushToken[push-c-token-000000000]"
    await client.post("/api/devices", json={"push_token": tok_b, "platform": "ios"}, headers=b_auth)
    await client.post("/api/devices", json={"push_token": tok_c, "platform": "ios"}, headers=c_auth)

    sent_batches: list[list[dict]] = []

    async def fake_post(messages):
        sent_batches.append(messages)
        return [{"status": "ok"} for _ in messages]

    monkeypatch.setattr(push, "_post_batch", fake_post)
    async def fake_online(user_ids):
        return {b_id}

    monkeypatch.setattr(push.hub, "online_among", fake_online)

    await push._notify_offline([uuid.UUID(b_id), uuid.UUID(c_id)], uuid.uuid4(), NO_SENDER)

    assert len(sent_batches) == 1
    tokens = [m["to"] for m in sent_batches[0]]
    assert tokens == [tok_c]
    assert sent_batches[0][0]["title"] == push.NEW_MESSAGE["en"]
    for auth, tok in ((b_auth, tok_b), (c_auth, tok_c)):
        await client.request("DELETE", "/api/devices", json={"push_token": tok}, headers=auth)


async def test_dead_tokens_are_pruned(client, session, monkeypatch):
    _, auth = await signup(client)
    tok = "ExponentPushToken[push-dead-token-000000]"
    await client.post("/api/devices", json={"push_token": tok, "platform": "ios"}, headers=auth)
    me = (await client.get("/api/users/me", headers=auth)).json()["id"]

    async def fake_post(messages):
        return [
            {"status": "error", "message": "gone", "details": {"error": "DeviceNotRegistered"}}
            for _ in messages
        ]

    monkeypatch.setattr(push, "_post_batch", fake_post)
    monkeypatch.setattr(push.hub, "online_among", _nobody_online)

    await push._notify_offline([uuid.UUID(me)], uuid.uuid4(), NO_SENDER)

    assert await _device_rows(session, tok) == []


async def test_pruning_is_aligned_per_batch(client, session, monkeypatch):
    _, auth = await signup(client)
    toks = [f"ExponentPushToken[batch-{i}-00000000000000]" for i in range(3)]
    for tok in toks:
        await client.post("/api/devices", json={"push_token": tok, "platform": "ios"}, headers=auth)
    me = (await client.get("/api/users/me", headers=auth)).json()["id"]

    monkeypatch.setattr(push, "_EXPO_BATCH_LIMIT", 2)
    monkeypatch.setattr(push.hub, "online_among", _nobody_online)

    async def fake_post(messages):
        return [{"status": "ok"} for _ in messages]

    prune_calls: list[int] = []

    async def spy_prune(tokens, tickets):
        assert len(tokens) == len(tickets), "each batch's tokens and tickets must align"
        prune_calls.append(len(tokens))

    monkeypatch.setattr(push, "_post_batch", fake_post)
    monkeypatch.setattr(push, "_prune_dead_tokens", spy_prune)

    await push._notify_offline([uuid.UUID(me)], uuid.uuid4(), NO_SENDER)

    assert prune_calls == [2, 1]
    for tok in toks:
        await client.request("DELETE", "/api/devices", json={"push_token": tok}, headers=auth)


async def test_push_failure_is_swallowed(client, session, monkeypatch):
    _, auth = await signup(client)
    tok = "ExponentPushToken[push-boom-token-000000]"
    await client.post("/api/devices", json={"push_token": tok, "platform": "ios"}, headers=auth)
    me = (await client.get("/api/users/me", headers=auth)).json()["id"]

    async def fake_post(messages):
        raise RuntimeError("expo is down")

    monkeypatch.setattr(push, "_post_batch", fake_post)
    monkeypatch.setattr(push.hub, "online_among", _nobody_online)

    await push._notify_offline([uuid.UUID(me)], uuid.uuid4(), NO_SENDER)
    await client.request("DELETE", "/api/devices", json={"push_token": tok}, headers=auth)


async def _nobody_online(user_ids):
    return set()


async def test_a_group_push_does_not_name_the_group(client, session, monkeypatch):
    from app.models import Chat, ChatMember, User

    me_id, auth = await signup(client)
    tok = "ExponentPushToken[push-grp-token-00000000]"
    await client.post("/api/devices", json={"push_token": tok, "platform": "ios"}, headers=auth)

    chat = Chat(type="group", title="Реліз")
    session.add(chat)
    await session.flush()
    session.add(ChatMember(chat_id=chat.id, user_id=uuid.UUID(me_id)))
    await session.commit()

    sent: list[list[dict]] = []

    async def fake_post(messages):
        sent.append(messages)
        return [{"status": "ok"} for _ in messages]

    async def nobody_online(user_ids):
        return set()

    monkeypatch.setattr(push, "_post_batch", fake_post)
    monkeypatch.setattr(push.hub, "online_among", nobody_online)

    await push._notify_offline([uuid.UUID(me_id)], chat.id, NO_SENDER)

    assert sent[0][0] == {
        "to": tok,
        "title": push.NEW_MESSAGE["en"],
        "sound": "default",
        "badge": 0,
        "data": {"chat_id": str(chat.id)},
    }, "a group title is as telling as the message; the payload carries neither"
    await client.request("DELETE", "/api/devices", json={"push_token": tok}, headers=auth)
    await session.delete(await session.get(Chat, chat.id))
    await session.commit()


async def test_the_icon_number_agrees_with_the_chat_list(client, session, monkeypatch):
    from app.models import Message, MessageDeletion

    me_id, me = await signup(client)
    b_id, _ = await signup(client)
    c_id, _ = await signup(client)
    tok = "ExponentPushToken[push-badge-token-000000]"
    await client.post("/api/devices", json={"push_token": tok, "platform": "ios"}, headers=me)
    with_b = (await client.post("/api/chats", json={"user_id": b_id}, headers=me)).json()["id"]
    with_c = (await client.post("/api/chats", json={"user_id": c_id}, headers=me)).json()["id"]

    def says(chat_id, sender_id, **extra):
        message = Message(
            chat_id=uuid.UUID(chat_id), sender_id=uuid.UUID(sender_id), source_lang="uk",
            original_text="текст", **extra,
        )
        session.add(message)
        return message

    says(with_b, b_id)
    says(with_b, b_id)
    says(with_b, me_id)
    says(with_c, c_id)
    says(with_c, c_id, deleted_at=dt.datetime.now(dt.UTC))
    hidden = says(with_c, c_id)
    await session.flush()
    session.add(MessageDeletion(message_id=hidden.id, user_id=uuid.UUID(me_id)))
    await session.commit()

    sent: list[list[dict]] = []

    async def fake_post(messages):
        sent.append(messages)
        return [{"status": "ok"} for _ in messages]

    monkeypatch.setattr(push, "_post_batch", fake_post)
    monkeypatch.setattr(push.hub, "online_among", _nobody_online)

    await push._notify_offline([uuid.UUID(me_id)], uuid.UUID(with_b), NO_SENDER)

    listed = sum(c["unread_count"] for c in (await client.get("/api/chats", headers=me)).json())
    assert listed == 3
    assert sent[0][0]["badge"] == listed

    await client.post(f"/api/chats/{with_b}/read", headers=me)
    await push._notify_offline([uuid.UUID(me_id)], uuid.UUID(with_c), NO_SENDER)
    assert sent[1][0]["badge"] == 1
    await client.request("DELETE", "/api/devices", json={"push_token": tok}, headers=me)


async def test_a_push_is_written_in_the_readers_own_language(client, session, monkeypatch):
    from app.models import Chat, ChatMember

    me_id, auth = await signup(client)
    assert (
        await client.patch("/api/users/me", json={"reading_language": "uk"}, headers=auth)
    ).status_code == 200
    tok = "ExponentPushToken[push-dir-token-00000000]"
    await client.post("/api/devices", json={"push_token": tok, "platform": "ios"}, headers=auth)

    chat = Chat(type="direct", direct_key=f"{me_id}:{uuid.uuid4()}", title="Не має бути")
    session.add(chat)
    await session.flush()
    session.add(ChatMember(chat_id=chat.id, user_id=uuid.UUID(me_id)))
    await session.commit()

    sent: list[list[dict]] = []

    async def fake_post(messages):
        sent.append(messages)
        return [{"status": "ok"} for _ in messages]

    async def nobody_online(user_ids):
        return set()

    monkeypatch.setattr(push, "_post_batch", fake_post)
    monkeypatch.setattr(push.hub, "online_among", nobody_online)

    await push._notify_offline([uuid.UUID(me_id)], chat.id, NO_SENDER)

    assert sent[0][0]["title"] == push.NEW_MESSAGE["uk"] == "Нове повідомлення"
    await client.request("DELETE", "/api/devices", json={"push_token": tok}, headers=auth)
    await session.delete(await session.get(Chat, chat.id))
    await session.commit()


async def test_two_readers_of_the_same_message_get_two_languages(client, session, monkeypatch):
    _, ukrainian = await signup(client)
    _, french = await signup(client)
    tok_uk = "ExponentPushToken[push-lang-uk-00000000]"
    tok_fr = "ExponentPushToken[push-lang-fr-00000000]"
    for auth, tok, language in ((ukrainian, tok_uk, "uk"), (french, tok_fr, "fr")):
        await client.patch("/api/users/me", json={"reading_language": language}, headers=auth)
        await client.post(
            "/api/devices", json={"push_token": tok, "platform": "ios"}, headers=auth
        )
    ids = [
        uuid.UUID((await client.get("/api/users/me", headers=auth)).json()["id"])
        for auth in (ukrainian, french)
    ]

    captured: list[dict] = []

    async def fake_post(messages):
        captured.extend(messages)
        return [{"status": "ok"} for _ in messages]

    monkeypatch.setattr(push, "_post_batch", fake_post)
    monkeypatch.setattr(push.hub, "online_among", _nobody_online)

    await push._notify_offline(ids, uuid.uuid4(), NO_SENDER)

    by_token = {m["to"]: m["title"] for m in captured}
    assert by_token == {tok_uk: push.NEW_MESSAGE["uk"], tok_fr: push.NEW_MESSAGE["fr"]}
    for auth, tok in ((ukrainian, tok_uk), (french, tok_fr)):
        await client.request("DELETE", "/api/devices", json={"push_token": tok}, headers=auth)


async def test_a_failed_translation_pushes_the_original_not_an_empty_buzz(session, monkeypatch):
    from app.models import Chat, ChatMember, Message, User
    from app.services.translation import service as translation_service
    from app.services.translation import worker

    a = User(display_name="Богдан", reading_language="uk")
    b = User(display_name="Pierre", reading_language="fr")
    session.add_all([a, b])
    await session.flush()
    chat = Chat(type="direct", direct_key=":".join(sorted([str(a.id), str(b.id)])))
    session.add(chat)
    await session.flush()
    session.add_all(
        [ChatMember(chat_id=chat.id, user_id=a.id), ChatMember(chat_id=chat.id, user_id=b.id)]
    )
    message = Message(
        chat_id=chat.id, sender_id=a.id, source_lang="uk", original_text="Зустріч о 14:00"
    )
    session.add(message)
    await session.commit()

    class _Broken:
        async def translate(self, req):
            raise RuntimeError("provider is down")

    sent: list[tuple[list, uuid.UUID, uuid.UUID]] = []
    monkeypatch.setattr(translation_service, "_RETRY_DELAY_SECONDS", 0)
    monkeypatch.setattr(
        worker.push,
        "notify_offline_later",
        lambda ids, chat_id, sender, content=None: sent.append(
            (sorted(str(i) for i in ids), chat_id, sender)
        ),
    )

    await worker._handle(message.id, _Broken())

    assert sent == [([str(b.id)], chat.id, a.id)]

    await session.delete(await session.get(Chat, chat.id))
    for user in (a, b):
        await session.delete(await session.get(User, user.id))
    await session.commit()


async def test_one_live_socket_silences_every_device_that_person_owns(client, session, monkeypatch):
    me_id, auth = await signup(client)
    phone = "ExponentPushToken[two-dev-phone-0000000]"
    laptop = "ExponentPushToken[two-dev-laptop-000000]"
    for tok in (phone, laptop):
        await client.post("/api/devices", json={"push_token": tok, "platform": "ios"}, headers=auth)

    sent: list[list[dict]] = []

    async def fake_post(messages):
        sent.append(messages)
        return [{"status": "ok"} for _ in messages]

    async def they_are_online(user_ids):
        return {me_id}

    monkeypatch.setattr(push, "_post_batch", fake_post)
    monkeypatch.setattr(push.hub, "online_among", they_are_online)

    await push._notify_offline([uuid.UUID(me_id)], uuid.uuid4(), NO_SENDER)

    assert sent == [], "one socket silences both devices, not only the one holding it"

    monkeypatch.setattr(push.hub, "online_among", _nobody_online)
    await push._notify_offline([uuid.UUID(me_id)], uuid.uuid4(), NO_SENDER)

    assert sorted(m["to"] for m in sent[0]) == sorted([laptop, phone])
    for tok in (phone, laptop):
        await client.request("DELETE", "/api/devices", json={"push_token": tok}, headers=auth)


class TestTheOnlySentenceAPushCarries:

    def test_an_unknown_language_falls_back_rather_than_crashing(self):
        assert push.NEW_MESSAGE.get("zz", push.NEW_MESSAGE["en"]) == "New message"

    def test_no_sentence_leaves_a_hole_for_something_personal(self):
        assert all(
            "{" not in sentence and "%" not in sentence
            for sentence in push.NEW_MESSAGE.values()
        ), "a format placeholder here is how a name or a message gets back in"


class TestReceipts:
    @pytest.fixture(autouse=True)
    async def no_tickets_left_behind(self):
        from app.core.redis import redis_client

        await redis_client.delete(push._TICKETS_KEY)
        yield
        await redis_client.delete(push._TICKETS_KEY)

    async def _sent(self, ticket_id: str, token: str, seconds_ago: float) -> None:
        import time

        from app.core.redis import redis_client

        await redis_client.zadd(push._TICKETS_KEY, {f"{ticket_id} {token}": time.time() - seconds_ago})

    async def _tickets(self) -> list[str]:
        from app.core.redis import redis_client

        return await redis_client.zrange(push._TICKETS_KEY, 0, -1)

    async def test_an_accepted_push_is_remembered_to_ask_about_later(self):
        await push._remember_tickets(
            [TOKEN_A, TOKEN_B],
            [{"status": "ok", "id": "ticket-a"}, {"status": "error", "details": {"error": "DeviceNotRegistered"}}],
        )

        assert await self._tickets() == [f"ticket-a {TOKEN_A}"]

    async def test_sending_records_the_ticket(self, client, session, monkeypatch):
        _, auth = await signup(client)
        await client.post("/api/devices", json={"push_token": TOKEN_A, "platform": "ios"}, headers=auth)
        me = (await client.get("/api/users/me", headers=auth)).json()["id"]

        async def fake_post(messages):
            return [{"status": "ok", "id": "ticket-1"} for _ in messages]

        monkeypatch.setattr(push, "_post_batch", fake_post)
        monkeypatch.setattr(push.hub, "online_among", _nobody_online)

        await push._notify_offline([uuid.UUID(me)], uuid.uuid4(), NO_SENDER)

        assert await self._tickets() == [f"ticket-1 {TOKEN_A}"]
        await client.request("DELETE", "/api/devices", json={"push_token": TOKEN_A}, headers=auth)

    async def test_a_device_apple_disowned_is_dropped(self, client, session, monkeypatch):
        _, auth = await signup(client)
        await client.post("/api/devices", json={"push_token": TOKEN_A, "platform": "ios"}, headers=auth)
        await client.post("/api/devices", json={"push_token": TOKEN_B, "platform": "ios"}, headers=auth)
        await self._sent("gone", TOKEN_A, seconds_ago=push.RECEIPT_DELAY_SECONDS + 1)
        await self._sent("fine", TOKEN_B, seconds_ago=push.RECEIPT_DELAY_SECONDS + 1)

        async def receipts(ids):
            return {
                "gone": {"status": "error", "details": {"error": "DeviceNotRegistered"}},
                "fine": {"status": "ok"},
            }

        monkeypatch.setattr(push, "_fetch_receipts", receipts)

        assert await push.check_receipts_once() == 1
        assert await _device_rows(session, TOKEN_A) == []
        assert len(await _device_rows(session, TOKEN_B)) == 1
        assert await self._tickets() == []
        await client.request("DELETE", "/api/devices", json={"push_token": TOKEN_B}, headers=auth)

    async def test_a_receipt_that_cannot_be_ready_yet_is_not_asked_for(self, monkeypatch):
        await self._sent("fresh", TOKEN_A, seconds_ago=60)
        asked = []

        async def receipts(ids):
            asked.append(ids)
            return {}

        monkeypatch.setattr(push, "_fetch_receipts", receipts)

        await push.check_receipts_once()

        assert asked == []
        assert await self._tickets() == [f"fresh {TOKEN_A}"]

    async def test_a_ticket_older_than_expo_keeps_receipts_is_discarded_unread(self, monkeypatch):
        await self._sent("ancient", TOKEN_A, seconds_ago=push.RECEIPT_KEPT_SECONDS + 1)
        asked = []

        async def receipts(ids):
            asked.append(ids)
            return {}

        monkeypatch.setattr(push, "_fetch_receipts", receipts)

        await push.check_receipts_once()

        assert asked == []
        assert await self._tickets() == []

    async def test_a_failed_request_forgets_nothing(self, monkeypatch):
        await self._sent("due", TOKEN_A, seconds_ago=push.RECEIPT_DELAY_SECONDS + 1)

        async def receipts(ids):
            raise RuntimeError("expo is down")

        monkeypatch.setattr(push, "_fetch_receipts", receipts)

        with pytest.raises(RuntimeError):
            await push.check_receipts_once()

        assert await self._tickets() == [f"due {TOKEN_A}"]

    async def test_a_broken_push_key_is_reported_loudly_and_without_tokens(self, monkeypatch, caplog):
        await self._sent("t1", TOKEN_A, seconds_ago=push.RECEIPT_DELAY_SECONDS + 1)

        async def receipts(ids):
            return {"t1": {"status": "error", "details": {"error": "InvalidCredentials"}}}

        monkeypatch.setattr(push, "_fetch_receipts", receipts)

        with caplog.at_level("WARNING"):
            await push.check_receipts_once()

        records = [r for r in caplog.records if "push receipts" in r.getMessage()]
        assert [r.levelname for r in records] == ["ERROR"]
        assert "InvalidCredentials" in records[0].getMessage()
        assert TOKEN_A not in caplog.text

    async def test_more_receipts_than_one_request_holds_are_all_read(self, monkeypatch):
        monkeypatch.setattr(push, "_RECEIPTS_BATCH_LIMIT", 2)
        for n in range(5):
            await self._sent(f"t{n}", TOKEN_A, seconds_ago=push.RECEIPT_DELAY_SECONDS + 1)
        requests = []

        async def receipts(ids):
            requests.append(len(ids))
            return {}

        monkeypatch.setattr(push, "_fetch_receipts", receipts)

        await push.check_receipts_once()

        assert requests == [2, 2, 1]
        assert await self._tickets() == []


class TestTheSenderIsNamed:
    @pytest.fixture
    async def pushes(self, monkeypatch):
        sent: list[dict] = []

        async def fake_post(messages):
            sent.extend(messages)
            return [{"status": "ok"} for _ in messages]

        monkeypatch.setattr(push, "_post_batch", fake_post)
        monkeypatch.setattr(push.hub, "online_among", _nobody_online)
        return sent

    async def _reader(self, client, token, language="uk"):
        reader_id, auth = await signup(client)
        await client.patch("/api/users/me", json={"reading_language": language}, headers=auth)
        await client.post("/api/devices", json={"push_token": token, "platform": "ios"}, headers=auth)
        return reader_id, auth

    async def _sender(self, client, name):
        sender_id, auth = await signup(client)
        await client.patch("/api/users/me", json={"display_name": name}, headers=auth)
        return sender_id

    async def test_the_title_is_who_wrote_and_the_line_is_in_the_readers_language(
        self, client, pushes
    ):
        tok = "ExponentPushToken[push-named-token-00000]"
        reader_id, auth = await self._reader(client, tok, "de")
        sender_id = await self._sender(client, "Olena Kovalenko")

        await push._notify_offline([uuid.UUID(reader_id)], uuid.uuid4(), uuid.UUID(sender_id))

        assert pushes[0]["title"] == "Olena Kovalenko"
        assert pushes[0]["body"] == push.NEW_MESSAGE["de"]
        await client.request("DELETE", "/api/devices", json={"push_token": tok}, headers=auth)

    async def test_it_is_the_name_the_reader_saved_them_under(self, client, session, pushes):
        from app.models import Contact

        tok = "ExponentPushToken[push-alias-token-00000]"
        reader_id, auth = await self._reader(client, tok)
        sender_id = await self._sender(client, "Olena Kovalenko")
        other_id, other_auth = await self._reader(client, "ExponentPushToken[push-alias-other-0000]")
        session.add(
            Contact(owner_id=uuid.UUID(reader_id), contact_user_id=uuid.UUID(sender_id), alias="Олена склад")
        )
        await session.commit()

        await push._notify_offline(
            [uuid.UUID(reader_id), uuid.UUID(other_id)], uuid.uuid4(), uuid.UUID(sender_id)
        )

        titles = {m["to"]: m["title"] for m in pushes}
        assert titles[tok] == "Олена склад"
        assert titles["ExponentPushToken[push-alias-other-0000]"] == "Olena Kovalenko", (
            "one reader's alias must not leak into another reader's push"
        )
        await client.request("DELETE", "/api/devices", json={"push_token": tok}, headers=auth)
        await client.request(
            "DELETE", "/api/devices", json={"push_token": "ExponentPushToken[push-alias-other-0000]"},
            headers=other_auth,
        )

    async def test_a_sender_who_is_gone_leaves_the_plain_sentence(self, client, pushes):
        tok = "ExponentPushToken[push-gone-token-000000]"
        reader_id, auth = await self._reader(client, tok)

        await push._notify_offline([uuid.UUID(reader_id)], uuid.uuid4(), NO_SENDER)

        assert pushes[0]["title"] == push.NEW_MESSAGE["uk"]
        assert "body" not in pushes[0]
        await client.request("DELETE", "/api/devices", json={"push_token": tok}, headers=auth)
