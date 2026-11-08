import uuid

import pytest
import pytest_asyncio
from sqlalchemy import select

from app.core.config import settings
from app.core.redis import redis_client
from app.models import Message, MessageTranslation, MessageTranslationAsk, User
from app.services import chat as chat_service
from app.services import users as users_service
from app.services.translation.service import reads_in_original, translate_message
from conftest import signup
from test_translation_service import (
    _CountingProvider,
    _direct_chat,
    _group_chat,
    _message,
    _user,
)


async def _me(client, auth):
    return (await client.get("/api/users/me", headers=auth)).json()


async def _save(client, auth, **fields):
    return await client.patch("/api/users/me", json=fields, headers=auth)


async def test_a_new_account_understands_nothing_extra(client):
    _, auth = await signup(client)

    assert (await _me(client, auth))["understood_languages"] == []


async def test_a_person_saves_their_languages_in_the_order_they_gave(client):
    _, auth = await signup(client)
    await _save(client, auth, reading_language="uk")

    saved = await _save(client, auth, understood_languages=["pl", "en"])

    assert saved.status_code == 200
    assert saved.json()["understood_languages"] == ["pl", "en"]
    assert (await _me(client, auth))["understood_languages"] == ["pl", "en"]


async def test_a_language_given_twice_is_kept_once(client):
    _, auth = await signup(client)

    saved = await _save(client, auth, understood_languages=["pl", "fr", "pl"])

    assert saved.json()["understood_languages"] == ["pl", "fr"]


async def test_the_main_language_is_never_in_the_list(client):
    _, auth = await signup(client)
    await _save(client, auth, reading_language="uk")

    saved = await _save(client, auth, understood_languages=["uk", "pl"])

    assert saved.json()["understood_languages"] == ["pl"]


async def test_choosing_a_listed_language_as_the_main_one_takes_it_off_the_list(client):
    _, auth = await signup(client)
    await _save(client, auth, reading_language="uk", understood_languages=["pl", "en"])

    saved = await _save(client, auth, reading_language="pl")

    assert saved.json()["reading_language"] == "pl"
    assert saved.json()["understood_languages"] == ["en"]


async def test_changing_the_main_language_keeps_the_rest_of_the_list(client):
    _, auth = await signup(client)
    await _save(client, auth, reading_language="uk", understood_languages=["pl", "en"])

    saved = await _save(client, auth, reading_language="fr")

    assert saved.json()["understood_languages"] == ["pl", "en"]


async def test_an_empty_list_clears_it(client):
    _, auth = await signup(client)
    await _save(client, auth, understood_languages=["pl"])

    saved = await _save(client, auth, understood_languages=[])

    assert saved.json()["understood_languages"] == []


@pytest.mark.parametrize("answer", [["xx"], ["PL"], [""], "pl", [1], ["pl", "xx"]])
async def test_anything_but_a_list_of_known_languages_is_refused_and_nothing_changes(
    client, answer
):
    _, auth = await signup(client)
    await _save(client, auth, understood_languages=["fr"])

    refused = await _save(client, auth, understood_languages=answer)

    assert refused.status_code == 422
    assert (await _me(client, auth))["understood_languages"] == ["fr"]


async def test_saving_something_else_leaves_the_list_alone(client):
    _, auth = await signup(client)
    await _save(client, auth, understood_languages=["pl"])

    await _save(client, auth, display_name="Renamed")
    await _save(client, auth, understood_languages=None)

    assert (await _me(client, auth))["understood_languages"] == ["pl"]


async def test_the_people_i_talk_to_are_never_told(client):
    she_id, her_auth = await signup(client, "She")
    await _save(client, her_auth, understood_languages=["pl"])
    _, my_auth = await signup(client, "Me")
    await client.post("/api/chats", json={"user_id": she_id}, headers=my_auth)

    chats = (await client.get("/api/chats", headers=my_auth)).json()

    her = next(p for c in chats for p in c["participants"] if p["id"] == she_id)
    assert "understood_languages" not in her


async def test_the_administrators_are_never_told_either(client, admin, monkeypatch):
    monkeypatch.setattr(settings, "invite_only", True)
    _, admin_auth = admin
    she_id, her_auth = await signup(client, "She")
    await _save(client, her_auth, understood_languages=["pl"])

    rows = (await client.get("/api/admin/users", headers=admin_auth)).json()

    her = next(r for r in rows if r["user_id"] == she_id)
    assert "understood_languages" not in her


async def test_only_their_own_devices_hear_of_a_changed_list(client, monkeypatch):
    sent = []

    async def record(user_ids, frame):
        sent.append((user_ids, frame))

    monkeypatch.setattr(users_service.hub, "send_to_users", record)
    user_id, auth = await signup(client)
    sent.clear()

    await _save(client, auth, understood_languages=["pl"])

    assert len(sent) == 1
    audience, frame = sent[0]
    assert {str(person) for person in audience} == {user_id}
    assert frame["payload"]["understood_languages"] == ["pl"]


async def test_saving_the_same_list_again_tells_nobody(client, monkeypatch):
    sent = []

    async def record(user_ids, frame):
        sent.append(frame)

    monkeypatch.setattr(users_service.hub, "send_to_users", record)
    _, auth = await signup(client)
    await _save(client, auth, understood_languages=["pl"])
    sent.clear()

    await _save(client, auth, understood_languages=["pl"])

    assert sent == []


@pytest_asyncio.fixture(autouse=True)
async def clean_translation_cache():
    redis_client.connection_pool.reset()
    await redis_client.flushdb()
    yield
    redis_client.connection_pool.reset()


async def _reader(session, tag, reading, understood=()):
    person = await _user(session, tag, reading)
    person.understood_languages = list(understood)
    await session.flush()
    return person


async def test_a_message_in_a_language_the_reader_understands_costs_nothing(session):
    writer = await _user(session, "ul_w1@x.com", "pl")
    reader = await _reader(session, "ul_r1@x.com", "uk", ["pl"])
    chat = await _direct_chat(session, writer, reader)
    msg = await _message(session, chat, writer, "Cześć, jak się masz?", "pl")
    provider = _CountingProvider()

    plans = await translate_message(session, msg.id, provider)

    assert plans == []
    assert provider.calls == 0


async def test_a_message_in_any_other_language_is_still_translated(session):
    writer = await _user(session, "ul_w2@x.com", "fr")
    reader = await _reader(session, "ul_r2@x.com", "uk", ["pl", "en"])
    chat = await _direct_chat(session, writer, reader)
    msg = await _message(session, chat, writer, "Bonjour, ça va ?", "fr")
    provider = _CountingProvider()

    plans = await translate_message(session, msg.id, provider)

    assert provider.calls == 1
    assert [(p.target_lang, p.recipient_ids) for p in plans] == [("uk", [reader.id])]


async def test_pressing_translate_translates_a_message_in_an_understood_language(session):
    writer = await _user(session, "ul_w3@x.com", "pl")
    reader = await _reader(session, "ul_r3@x.com", "uk", ["pl"])
    chat = await _direct_chat(session, writer, reader)
    msg = await _message(session, chat, writer, "Dzień dobry wszystkim", "pl")
    provider = _CountingProvider()

    plans = await translate_message(session, msg.id, provider, frozenset({reader.id}))

    assert provider.calls == 1
    assert [(p.target_lang, p.recipient_ids) for p in plans] == [("uk", [reader.id])]


async def test_pressing_translate_under_the_reading_language_has_nothing_to_translate(session):
    writer = await _user(session, "ul_w4@x.com", "uk")
    reader = await _reader(session, "ul_r4@x.com", "uk")
    chat = await _direct_chat(session, writer, reader)
    msg = await _message(session, chat, writer, "Доброго дня", "uk")
    provider = _CountingProvider()

    plans = await translate_message(session, msg.id, provider, frozenset({reader.id}))

    assert plans == []
    assert provider.calls == 0


async def test_in_a_group_only_the_readers_who_need_it_are_translated_for(session):
    writer = await _user(session, "ul_w5@x.com", "pl")
    understands = await _reader(session, "ul_r5a@x.com", "uk", ["pl", "en"])
    needs_it = await _reader(session, "ul_r5b@x.com", "uk")
    same_language = await _reader(session, "ul_r5c@x.com", "pl")
    chat = await _group_chat(session, [writer, understands, needs_it, same_language])
    msg = await _message(session, chat, writer, "Spotkanie jest o piątej", "pl")
    provider = _CountingProvider()

    plans = await translate_message(session, msg.id, provider)

    assert provider.calls == 1
    assert [(p.target_lang, p.recipient_ids) for p in plans] == [("uk", [needs_it.id])]


async def test_the_socket_and_the_worker_share_one_rule_for_who_reads_the_original(session):
    main = await _reader(session, "ul_s1@x.com", "pl")
    listed = await _reader(session, "ul_s2@x.com", "uk", ["en", "pl"])
    other = await _reader(session, "ul_s3@x.com", "uk", ["en"])

    readers = set(await session.scalars(select(User.id).where(reads_in_original("pl"))))

    assert main.id in readers
    assert listed.id in readers
    assert other.id not in readers


async def _chat_with_a_message(client, session, reader_fields, source_lang):
    writer_id, writer_auth = await signup(client)
    reader_id, reader_auth = await signup(client)
    await client.patch("/api/users/me", json=reader_fields, headers=reader_auth)
    chat_id = (
        await client.post("/api/chats", json={"user_id": reader_id}, headers=writer_auth)
    ).json()["id"]
    msg = Message(
        chat_id=uuid.UUID(chat_id),
        sender_id=uuid.UUID(writer_id),
        source_lang=source_lang,
        original_text="Dzień dobry",
    )
    session.add(msg)
    await session.commit()
    return chat_id, msg.id, reader_auth


async def test_the_translate_button_is_refused_under_the_readers_own_language(client, session):
    chat_id, message_id, reader_auth = await _chat_with_a_message(
        client, session, {"reading_language": "pl"}, "pl"
    )

    refused = await client.post(
        f"/api/chats/{chat_id}/messages/{message_id}/translate", headers=reader_auth
    )

    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "already_in_your_language"


async def test_the_translate_button_is_accepted_under_an_understood_language(client, session):
    chat_id, message_id, reader_auth = await _chat_with_a_message(
        client, session, {"reading_language": "uk", "understood_languages": ["pl"]}, "pl"
    )

    accepted = await client.post(
        f"/api/chats/{chat_id}/messages/{message_id}/translate", headers=reader_auth
    )

    assert accepted.status_code == 202


async def test_a_conversation_in_four_languages_translates_only_the_one_not_understood(
    client, session, monkeypatch
):
    from app.services.translation import worker
    from app.services.translation.factory import create_provider

    writer_id, writer_auth = await signup(client, "Writer")
    reader_id, reader_auth = await signup(client, "Reader")
    await _save(
        client, reader_auth, reading_language="uk", understood_languages=["pl", "en"]
    )
    chat_id = (
        await client.post("/api/chats", json={"user_id": reader_id}, headers=writer_auth)
    ).json()["id"]
    sent = {}
    for lang, text in [
        ("pl", "Dzień dobry"),
        ("en", "Good morning"),
        ("fr", "Bonjour"),
        ("uk", "Добрий день"),
    ]:
        msg = Message(
            chat_id=uuid.UUID(chat_id),
            sender_id=uuid.UUID(writer_id),
            source_lang=lang,
            original_text=text,
        )
        session.add(msg)
        await session.flush()
        sent[lang] = msg.id
    await session.commit()
    delivered = []

    async def capture(user_ids, frame):
        delivered.append((sorted(str(person) for person in user_ids), frame))

    monkeypatch.setattr(worker.hub, "send_to_users", capture)
    monkeypatch.setattr(worker.push, "notify_offline_later", lambda *a, **k: None)
    provider = create_provider("mock")

    for message_id in sent.values():
        await worker._handle(message_id, provider)

    def translated_for_reader():
        return [
            frame["payload"]["source_lang"]
            for ids, frame in delivered
            if frame["type"] == "message.translated" and reader_id in ids
        ]

    assert translated_for_reader() == ["fr"]

    pressed = await client.post(
        f"/api/chats/{chat_id}/messages/{sent['pl']}/translate", headers=reader_auth
    )
    await worker._handle(sent["pl"], provider)

    assert pressed.status_code == 202
    assert translated_for_reader() == ["fr", "pl"]


async def _group_with_a_translation(client, session, translated=True):
    writer_id, writer_auth = await signup(client, "Writer")
    knows_id, knows_auth = await signup(client, "Knows")
    needs_id, needs_auth = await signup(client, "Needs")
    await _save(client, knows_auth, reading_language="uk", understood_languages=["pl"])
    await _save(client, needs_auth, reading_language="uk")
    chat_id = (
        await client.post(
            "/api/chats/group",
            json={"user_ids": [knows_id, needs_id], "title": "Team"},
            headers=writer_auth,
        )
    ).json()["id"]
    msg = Message(
        chat_id=uuid.UUID(chat_id),
        sender_id=uuid.UUID(writer_id),
        source_lang="pl",
        original_text="Spotkanie jest o piątej",
    )
    session.add(msg)
    await session.flush()
    if translated:
        session.add(
            MessageTranslation(
                message_id=msg.id,
                target_lang="uk",
                translated_text="Зустріч о п'ятій",
                provider="mock",
                model="mock-1",
                input_tokens=1,
                output_tokens=1,
            )
        )
    await session.commit()
    return {
        "chat_id": chat_id,
        "message_id": msg.id,
        "writer": (writer_id, writer_auth),
        "knows": (knows_id, knows_auth),
        "needs": (needs_id, needs_auth),
    }


async def _history_text(client, chat_id, auth):
    page = (await client.get(f"/api/chats/{chat_id}/messages", headers=auth)).json()
    return page["messages"][0]["translated_text"]


async def _preview_text(client, chat_id, auth):
    chats = (await client.get("/api/chats", headers=auth)).json()
    return next(c for c in chats if c["id"] == chat_id)["last_message"]["translated_text"]


async def test_a_translation_made_for_someone_else_is_not_shown_in_the_history(client, session):
    group = await _group_with_a_translation(client, session)

    assert await _history_text(client, group["chat_id"], group["knows"][1]) is None
    assert await _history_text(client, group["chat_id"], group["needs"][1]) == "Зустріч о п'ятій"


async def test_nor_in_the_chat_list_preview(client, session):
    group = await _group_with_a_translation(client, session)

    assert await _preview_text(client, group["chat_id"], group["knows"][1]) is None
    assert await _preview_text(client, group["chat_id"], group["needs"][1]) == "Зустріч о п'ятій"


async def test_nor_found_by_searching_the_words_of_it(client, session):
    group = await _group_with_a_translation(client, session)

    knows = await client.get("/api/chats/search", params={"q": "п'ятій"}, headers=group["knows"][1])
    needs = await client.get("/api/chats/search", params={"q": "п'ятій"}, headers=group["needs"][1])

    assert knows.json()["messages"] == []
    assert [hit["text"] for hit in needs.json()["messages"]] == ["Зустріч о п'ятій"]


async def test_a_language_not_on_the_list_is_still_shown_the_translation(client, session):
    group = await _group_with_a_translation(client, session)
    await _save(client, group["knows"][1], understood_languages=["en"])

    assert await _history_text(client, group["chat_id"], group["knows"][1]) == "Зустріч о п'ятій"


async def test_pressing_translate_makes_it_theirs_and_it_stays_after_a_reload(client, session):
    group = await _group_with_a_translation(client, session)
    chat_id, auth = group["chat_id"], group["knows"][1]

    pressed = await client.post(
        f"/api/chats/{chat_id}/messages/{group['message_id']}/translate", headers=auth
    )

    assert pressed.status_code == 202
    assert await _history_text(client, chat_id, auth) == "Зустріч о п'ятій"
    assert await _history_text(client, chat_id, auth) == "Зустріч о п'ятій"
    assert await _preview_text(client, chat_id, auth) == "Зустріч о п'ятій"


async def test_one_readers_press_does_not_show_it_to_the_others(client, session):
    group = await _group_with_a_translation(client, session)
    other_id, other_auth = await signup(client, "Other")
    await _save(client, other_auth, reading_language="uk", understood_languages=["pl"])
    await client.post(
        f"/api/chats/{group['chat_id']}/members",
        json={"user_ids": [other_id]},
        headers=group["writer"][1],
    )
    await client.post(
        f"/api/chats/{group['chat_id']}/messages/{group['message_id']}/translate",
        headers=group["knows"][1],
    )

    assert await _history_text(client, group["chat_id"], group["knows"][1]) == "Зустріч о п'ятій"
    assert await _history_text(client, group["chat_id"], other_auth) is None


async def test_pressing_twice_keeps_one_press(client, session):
    group = await _group_with_a_translation(client, session)
    url = f"/api/chats/{group['chat_id']}/messages/{group['message_id']}/translate"

    await client.post(url, headers=group["knows"][1])
    again = await client.post(url, headers=group["knows"][1])

    asks = await session.scalars(
        select(MessageTranslationAsk).where(MessageTranslationAsk.message_id == group["message_id"])
    )
    assert again.status_code == 202
    assert len(list(asks)) == 1


async def test_editing_the_message_takes_back_the_press_with_the_old_translation(client, session):
    group = await _group_with_a_translation(client, session)
    await client.post(
        f"/api/chats/{group['chat_id']}/messages/{group['message_id']}/translate",
        headers=group["knows"][1],
    )

    await chat_service.edit_message(
        session,
        uuid.UUID(group["chat_id"]),
        uuid.UUID(group["writer"][0]),
        group["message_id"],
        "Spotkanie jest o szóstej",
        "pl",
    )
    await session.commit()

    asks = await session.scalars(
        select(MessageTranslationAsk).where(MessageTranslationAsk.message_id == group["message_id"])
    )
    assert list(asks) == []
    assert await _history_text(client, group["chat_id"], group["knows"][1]) is None


async def test_twelve_languages_are_accepted_and_the_main_one_is_dropped(client):
    _, auth = await signup(client)
    every = ["uk", "en", "fr", "es", "de", "pl", "ru", "it", "nl", "tr", "ro", "ar"]

    saved = await _save(client, auth, reading_language="uk", understood_languages=every)

    assert saved.status_code == 200
    assert saved.json()["understood_languages"] == every[1:]


async def test_more_than_twelve_is_refused_even_when_repeats_would_shrink_it(client):
    _, auth = await signup(client)

    refused = await _save(client, auth, understood_languages=["pl"] * 13)

    assert refused.status_code == 422


async def _pending(client, chat_id, auth):
    page = (await client.get(f"/api/chats/{chat_id}/messages", headers=auth)).json()
    return page["messages"][0]["translation_pending"]


async def test_a_reader_who_understands_it_is_not_told_a_translation_is_on_its_way(
    client, session
):
    from app.services.queue import enqueue_translation

    group = await _group_with_a_translation(client, session, translated=False)
    await enqueue_translation(group["message_id"])

    assert await _pending(client, group["chat_id"], group["knows"][1]) is False
    assert await _pending(client, group["chat_id"], group["needs"][1]) is True


async def test_but_once_they_press_translate_one_is_on_its_way(client, session):
    group = await _group_with_a_translation(client, session, translated=False)
    await client.post(
        f"/api/chats/{group['chat_id']}/messages/{group['message_id']}/translate",
        headers=group["knows"][1],
    )

    assert await _pending(client, group["chat_id"], group["knows"][1]) is True


async def test_an_author_pressing_translate_under_their_own_message_changes_nothing(
    client, session
):
    group = await _group_with_a_translation(client, session, translated=False)

    pressed = await client.post(
        f"/api/chats/{group['chat_id']}/messages/{group['message_id']}/translate",
        headers=group["writer"][1],
    )

    asks = await session.scalars(
        select(MessageTranslationAsk).where(MessageTranslationAsk.message_id == group["message_id"])
    )
    assert pressed.status_code == 202
    assert list(asks) == []

