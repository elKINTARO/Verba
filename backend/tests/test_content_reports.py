import datetime as dt
import json
import uuid
from typing import get_args

import pytest
import pytest_asyncio
from sqlalchemy import func, select, update

from app.api.deps import CONTENT_REPORT_MAX
from app.models import (
    Attachment,
    ChatMember,
    ContentReport,
    Message,
    MessageDeletion,
    MessageTranslation,
)
from app.core.redis import redis_client
from app.models.content_report import REASONS
from app.schemas.content_report import ContentReportRequest
from app.services import push
from conftest import signup

START = dt.datetime(2026, 10, 1, 9, 0, tzinfo=dt.timezone.utc)


@pytest_asyncio.fixture(autouse=True)
async def quiet_admin_push(monkeypatch):
    monkeypatch.setattr(push, "notify_admins_later", lambda: None)
    await redis_client.delete(push._ADMIN_PUSH_KEY)
    yield
    await redis_client.delete(push._ADMIN_PUSH_KEY)


@pytest_asyncio.fixture
async def scene(client, session):
    author_id, author_auth = await signup(client, "Pierre")
    reporter_id, reporter_auth = await signup(client, "Olena")
    await client.patch("/api/users/me", json={"reading_language": "en"}, headers=reporter_auth)
    chat = (
        await client.post("/api/chats", json={"user_id": reporter_id}, headers=author_auth)
    ).json()
    return dict(
        chat_id=chat["id"],
        author_id=author_id,
        author=author_auth,
        reporter_id=reporter_id,
        reporter=reporter_auth,
    )


async def _say(session, scene, text, minute, translation=None, sender="author", chat_id=None):
    message = Message(
        chat_id=uuid.UUID(chat_id or scene["chat_id"]),
        sender_id=uuid.UUID(scene[f"{sender}_id"]),
        source_lang="uk",
        original_text=text,
        created_at=START + dt.timedelta(minutes=minute),
    )
    session.add(message)
    await session.flush()
    if translation:
        session.add(
            MessageTranslation(
                message_id=message.id,
                target_lang="en",
                translated_text=translation,
                provider="claude",
                model="claude-haiku-4-5",
            )
        )
    await session.commit()
    return message


async def _report(client, scene, message, reason="harassment", comment=None, auth=None, chat_id=None):
    return await client.post(
        f"/api/chats/{chat_id or scene['chat_id']}/messages/{message.id}/report-content",
        json={"reason": reason, "comment": comment},
        headers=auth or scene["reporter"],
    )


async def _rows(session, message):
    return list(
        await session.scalars(select(ContentReport).where(ContentReport.message_id == message.id))
    )


async def test_a_reader_reports_a_message_and_it_waits_for_an_administrator(client, session, scene):
    message = await _say(session, scene, "Ти ніхто", 5, "You are nobody")

    sent = await _report(client, scene, message, "harassment", "Пише так щодня")

    assert sent.status_code == 204
    [row] = await _rows(session, message)
    assert (row.reason, row.comment, row.status) == ("harassment", "Пише так щодня", "open")
    assert str(row.reporter_id) == scene["reporter_id"]
    assert str(row.reported_user_id) == scene["author_id"]
    assert str(row.chat_id) == scene["chat_id"]


async def test_the_snapshot_holds_the_original_and_the_translation_the_reporter_saw(
    client, session, scene
):
    message = await _say(session, scene, "Ти ніхто", 5, "You are nobody")

    await _report(client, scene, message)

    [row] = await _rows(session, message)
    assert row.snapshot["message"]["sender"] == "Pierre"
    assert row.snapshot["message"]["original_text"] == "Ти ніхто"
    assert row.snapshot["message"]["translated_text"] == "You are nobody"
    assert row.snapshot["message"]["source_lang"] == "uk"
    assert row.snapshot["target_lang"] == "en"


async def test_a_message_the_author_edits_afterwards_is_still_reported_as_it_was(
    client, session, scene
):
    message = await _say(session, scene, "Ти ніхто", 5)
    await _report(client, scene, message)

    await session.execute(
        update(Message).where(Message.id == message.id).values(original_text="Вибач")
    )
    await session.commit()

    [row] = await _rows(session, message)
    assert row.snapshot["message"]["original_text"] == "Ти ніхто"


async def test_the_context_is_the_five_messages_before_it_oldest_first_each_with_its_translation(
    client, session, scene
):
    for minute in range(7):
        await _say(session, scene, f"рядок {minute}", minute, f"line {minute}")
    reported = await _say(session, scene, "Ти ніхто", 7, "You are nobody", sender="author")
    await _say(session, scene, "пізніше", 8)

    await _report(client, scene, reported)

    [row] = await _rows(session, reported)
    context = row.snapshot["context"]
    assert [line["original_text"] for line in context] == [f"рядок {n}" for n in range(2, 7)]
    assert [line["translated_text"] for line in context] == [f"line {n}" for n in range(2, 7)]


async def test_the_context_names_the_authors_of_the_lines(client, session, scene):
    await _say(session, scene, "Добрий день", 1, "Good day", sender="reporter")
    reported = await _say(session, scene, "Ти ніхто", 2)

    await _report(client, scene, reported)

    [row] = await _rows(session, reported)
    assert [line["sender"] for line in row.snapshot["context"]] == ["Olena"]


async def test_the_context_leaves_out_what_the_reporter_deleted_for_themselves(
    client, session, scene
):
    kept = await _say(session, scene, "лишилось", 1)
    gone = await _say(session, scene, "прибрано", 2)
    session.add(MessageDeletion(message_id=gone.id, user_id=uuid.UUID(scene["reporter_id"])))
    reported = await _say(session, scene, "Ти ніхто", 3)
    await session.commit()

    await _report(client, scene, reported)

    [row] = await _rows(session, reported)
    assert [line["original_text"] for line in row.snapshot["context"]] == [kept.original_text]


async def test_the_context_leaves_out_what_was_deleted_for_everyone(client, session, scene):
    await _say(session, scene, "лишилось", 1)
    erased = await _say(session, scene, "", 2)
    await session.execute(
        update(Message).where(Message.id == erased.id).values(deleted_at=START)
    )
    reported = await _say(session, scene, "Ти ніхто", 3)
    await session.commit()

    await _report(client, scene, reported)

    [row] = await _rows(session, reported)
    assert [line["original_text"] for line in row.snapshot["context"]] == ["лишилось"]


async def test_the_context_starts_after_the_moment_the_reporter_cleared_the_chat(
    client, session, scene
):
    await _say(session, scene, "до очищення", 1)
    await session.execute(
        update(ChatMember)
        .where(
            ChatMember.chat_id == uuid.UUID(scene["chat_id"]),
            ChatMember.user_id == uuid.UUID(scene["reporter_id"]),
        )
        .values(hidden_at=START + dt.timedelta(minutes=2))
    )
    after = await _say(session, scene, "після", 3)
    reported = await _say(session, scene, "Ти ніхто", 4)
    await session.commit()

    await _report(client, scene, reported)

    [row] = await _rows(session, reported)
    assert [line["original_text"] for line in row.snapshot["context"]] == [after.original_text]


async def test_the_snapshot_names_the_attachment_and_keeps_no_phone_number(client, session, scene):
    message = await _say(session, scene, "Дивись", 1)
    session.add(
        Attachment(
            owner_id=uuid.UUID(scene["author_id"]),
            message_id=message.id,
            kind="file",
            storage_key=f"test/{uuid.uuid4()}",
            file_name="threat.pdf",
            content_type="application/pdf",
            size_bytes=10,
        )
    )
    await session.commit()

    await _report(client, scene, message)

    [row] = await _rows(session, message)
    assert row.snapshot["attachment"] == {"kind": "file", "file_name": "threat.pdf"}
    assert "+38" not in json.dumps(row.snapshot)


async def test_the_snapshot_of_a_voice_message_says_it_is_a_recording(client, session, scene):
    message = await _say(session, scene, "", 1)
    session.add(
        Attachment(
            owner_id=uuid.UUID(scene["author_id"]),
            message_id=message.id,
            kind="audio",
            storage_key=f"test/{uuid.uuid4()}",
            file_name="voice.m4a",
            content_type="audio/mp4",
            size_bytes=48_000,
            duration_ms=23_400,
        )
    )
    await session.commit()

    await _report(client, scene, message)

    [row] = await _rows(session, message)
    assert row.snapshot["attachment"] == {"kind": "audio", "file_name": "voice.m4a"}
    assert row.snapshot["message"]["original_text"] == ""


async def test_a_message_without_a_file_has_no_attachment_in_the_snapshot(client, session, scene):
    message = await _say(session, scene, "Ти ніхто", 1)

    await _report(client, scene, message)

    [row] = await _rows(session, message)
    assert row.snapshot["attachment"] is None


async def test_nobody_can_report_their_own_message(client, session, scene):
    own = await _say(session, scene, "Я сам", 1, sender="reporter")

    sent = await _report(client, scene, own)

    assert sent.status_code == 404
    assert await _rows(session, own) == []


async def test_a_message_deleted_for_everyone_cannot_be_reported(client, session, scene):
    message = await _say(session, scene, "", 1)
    await session.execute(update(Message).where(Message.id == message.id).values(deleted_at=START))
    await session.commit()

    sent = await _report(client, scene, message)

    assert sent.status_code == 404
    assert await _rows(session, message) == []


async def test_a_message_the_reporter_deleted_for_themselves_cannot_be_reported(
    client, session, scene
):
    message = await _say(session, scene, "Ти ніхто", 1)
    session.add(MessageDeletion(message_id=message.id, user_id=uuid.UUID(scene["reporter_id"])))
    await session.commit()

    sent = await _report(client, scene, message)

    assert sent.status_code == 404
    assert await _rows(session, message) == []


async def test_a_message_from_a_chat_the_reporter_is_not_in_cannot_be_reported(
    client, session, scene
):
    message = await _say(session, scene, "Приватно", 1)
    _, outsider = await signup(client, "Nosy")

    sent = await _report(client, scene, message, auth=outsider)

    assert sent.status_code == 404
    assert await _rows(session, message) == []


async def test_the_chat_in_the_path_has_to_be_the_chat_of_the_message(client, session, scene):
    message = await _say(session, scene, "Ти ніхто", 1)
    other = (
        await client.post(
            "/api/chats", json={"user_id": scene["author_id"]}, headers=scene["reporter"]
        )
    ).json()
    group = (
        await client.post(
            "/api/chats/group",
            json={"title": "Інша", "user_ids": [scene["author_id"]]},
            headers=scene["reporter"],
        )
    ).json()
    assert other["id"] == scene["chat_id"]

    sent = await _report(client, scene, message, chat_id=group["id"])

    assert sent.status_code == 404
    assert await _rows(session, message) == []


async def test_reporting_again_replaces_the_reason_and_comment_and_keeps_one_report(
    client, session, scene
):
    message = await _say(session, scene, "Ти ніхто", 1, "You are nobody")
    await _report(client, scene, message, "spam", "перше")
    await session.execute(
        update(Message).where(Message.id == message.id).values(original_text="Вибач")
    )
    await session.commit()

    again = await _report(client, scene, message, "threat", "друге")

    assert again.status_code == 204
    [row] = await _rows(session, message)
    assert (row.reason, row.comment) == ("threat", "друге")
    assert row.snapshot["message"]["original_text"] == "Ти ніхто"


async def test_two_readers_reporting_one_message_make_two_reports(client, session, scene):
    third_id, third = await signup(client, "Third")
    group = (
        await client.post(
            "/api/chats/group",
            json={"title": "Команда", "user_ids": [scene["reporter_id"], third_id]},
            headers=scene["author"],
        )
    ).json()
    message = await _say(session, scene, "Всім привіт", 1, chat_id=group["id"])

    await _report(client, scene, message, chat_id=group["id"])
    await _report(client, scene, message, auth=third, chat_id=group["id"])

    assert len(await _rows(session, message)) == 2


async def test_the_twenty_first_report_in_an_hour_is_refused(client, session, scene):
    messages = [await _say(session, scene, f"гидота {n}", n) for n in range(CONTENT_REPORT_MAX + 1)]

    answers = [(await _report(client, scene, message)).status_code for message in messages]

    assert answers == [204] * CONTENT_REPORT_MAX + [429]
    assert await session.scalar(select(func.count()).select_from(ContentReport)) >= CONTENT_REPORT_MAX


async def test_a_reason_nobody_listed_is_refused(client, session, scene):
    message = await _say(session, scene, "Ти ніхто", 1)

    sent = await _report(client, scene, message, reason="boring")

    assert sent.status_code == 422
    assert await _rows(session, message) == []


async def test_a_report_needs_a_reason(client, session, scene):
    message = await _say(session, scene, "Ти ніхто", 1)

    sent = await client.post(
        f"/api/chats/{scene['chat_id']}/messages/{message.id}/report-content",
        json={},
        headers=scene["reporter"],
    )

    assert sent.status_code == 422


async def test_a_comment_over_five_hundred_characters_is_refused(client, session, scene):
    message = await _say(session, scene, "Ти ніхто", 1)

    sent = await _report(client, scene, message, comment="а" * 501)

    assert sent.status_code == 422


async def test_a_blank_comment_is_stored_as_none(client, session, scene):
    message = await _say(session, scene, "Ти ніхто", 1)

    await _report(client, scene, message, comment="   ")

    [row] = await _rows(session, message)
    assert row.comment is None


async def test_a_report_needs_a_signed_in_reader(client, session, scene):
    message = await _say(session, scene, "Ти ніхто", 1)

    sent = await client.post(
        f"/api/chats/{scene['chat_id']}/messages/{message.id}/report-content",
        json={"reason": "spam"},
    )

    assert sent.status_code == 401


def test_the_reasons_the_api_takes_are_the_reasons_the_table_takes():
    assert set(get_args(ContentReportRequest.model_fields["reason"].annotation)) == set(REASONS)


async def _register(client, auth, token):
    await client.post("/api/devices", json={"push_token": token, "platform": "ios"}, headers=auth)


async def _sent_to_admins(monkeypatch):
    sent: list[dict] = []

    async def fake_post(messages):
        sent.extend(messages)
        return [{"status": "ok"} for _ in messages]

    monkeypatch.setattr(push, "_post_batch", fake_post)
    await push._notify_admins()
    return sent


async def test_every_administrator_is_pushed_and_nobody_else(client, session, admin, monkeypatch):
    _, admin_auth = admin
    other_admin_id, other_admin_auth = await signup(client, "Second")
    await session.execute(
        update(push.User).where(push.User.id == uuid.UUID(other_admin_id)).values(is_admin=True)
    )
    await session.commit()
    _, plain_auth = await signup(client, "Plain")
    tokens = {name: f"ExponentPushToken[{name}-{uuid.uuid4().hex}]" for name in ("a", "b", "c")}
    await _register(client, admin_auth, tokens["a"])
    await _register(client, other_admin_auth, tokens["b"])
    await _register(client, plain_auth, tokens["c"])

    sent = await _sent_to_admins(monkeypatch)

    assert {m["to"] for m in sent if m["to"] in tokens.values()} == {tokens["a"], tokens["b"]}


async def test_the_push_to_an_administrator_has_no_text_name_or_chat(
    client, session, admin, monkeypatch
):
    admin_id, admin_auth = admin
    token = f"ExponentPushToken[{uuid.uuid4().hex}]"
    await _register(client, admin_auth, token)

    sent = await _sent_to_admins(monkeypatch)

    [mine] = [m for m in sent if m["to"] == token]
    assert set(mine) == {"to", "title", "sound", "data"}
    assert mine["data"] == {"kind": "content_report"}


async def test_the_push_to_an_administrator_speaks_their_language(client, session, admin, monkeypatch):
    admin_id, admin_auth = admin
    await client.patch("/api/users/me", json={"reading_language": "uk"}, headers=admin_auth)
    token = f"ExponentPushToken[{uuid.uuid4().hex}]"
    await _register(client, admin_auth, token)

    sent = await _sent_to_admins(monkeypatch)

    [mine] = [m for m in sent if m["to"] == token]
    assert mine["title"] == push.NEW_REPORT["uk"]


async def test_a_new_report_pushes_the_administrators_and_a_repeat_does_not(
    client, session, scene, monkeypatch
):
    pushes = []
    monkeypatch.setattr(push, "notify_admins_later", lambda: pushes.append(1))
    message = await _say(session, scene, "Ти ніхто", 1)

    await _report(client, scene, message, "spam")
    await _report(client, scene, message, "threat")

    assert pushes == [1]


async def test_a_report_that_is_refused_pushes_nobody(client, session, scene, monkeypatch):
    pushes = []
    monkeypatch.setattr(push, "notify_admins_later", lambda: pushes.append(1))
    own = await _say(session, scene, "Я сам", 1, sender="reporter")

    await _report(client, scene, own)

    assert pushes == []


async def _sent_once_a_minute(monkeypatch, token, times):
    sent: list[dict] = []

    async def fake_post(messages):
        sent.extend(messages)
        return [{"status": "ok"} for _ in messages]

    monkeypatch.setattr(push, "_post_batch", fake_post)
    for _ in range(times):
        await push._notify_admins_once_a_minute()
    return [m for m in sent if m["to"] == token]


async def test_reports_a_few_seconds_apart_ring_the_administrators_once(
    client, session, admin, monkeypatch
):
    _, admin_auth = admin
    token = f"ExponentPushToken[{uuid.uuid4().hex}]"
    await _register(client, admin_auth, token)

    rung = await _sent_once_a_minute(monkeypatch, token, times=3)

    assert len(rung) == 1


async def test_the_administrators_are_rung_again_once_the_minute_is_up(
    client, session, admin, monkeypatch
):
    _, admin_auth = admin
    token = f"ExponentPushToken[{uuid.uuid4().hex}]"
    await _register(client, admin_auth, token)
    await _sent_once_a_minute(monkeypatch, token, times=1)

    await redis_client.delete(push._ADMIN_PUSH_KEY)
    rung = await _sent_once_a_minute(monkeypatch, token, times=1)

    assert len(rung) == 1


async def test_the_pause_between_pushes_to_the_administrators_is_a_minute(
    client, session, admin, monkeypatch
):
    _, admin_auth = admin
    token = f"ExponentPushToken[{uuid.uuid4().hex}]"
    await _register(client, admin_auth, token)
    await _sent_once_a_minute(monkeypatch, token, times=1)

    left = await redis_client.ttl(push._ADMIN_PUSH_KEY)

    assert 0 < left <= push.ADMIN_PUSH_INTERVAL_SECONDS == 60


async def test_when_redis_cannot_be_asked_the_administrators_are_rung_anyway(
    client, session, admin, monkeypatch
):
    _, admin_auth = admin
    token = f"ExponentPushToken[{uuid.uuid4().hex}]"
    await _register(client, admin_auth, token)

    async def broken(*_args, **_kwargs):
        raise ConnectionError("redis is down")

    monkeypatch.setattr(push.redis_client, "set", broken)

    rung = await _sent_once_a_minute(monkeypatch, token, times=2)

    assert len(rung) == 2


async def test_the_snapshot_of_a_voice_message_keeps_no_translation_of_its_words(
    client, session, scene
):
    message = await _say(session, scene, "", 1, translation="the words of a recording")
    session.add(
        Attachment(
            owner_id=uuid.UUID(scene["author_id"]),
            message_id=message.id,
            kind="audio",
            storage_key=f"test/{uuid.uuid4()}",
            file_name="voice.m4a",
            content_type="audio/mp4",
            size_bytes=48_000,
            duration_ms=23_400,
        )
    )
    await session.commit()

    await _report(client, scene, message)

    [row] = await _rows(session, message)
    assert row.snapshot["message"]["translated_text"] is None
