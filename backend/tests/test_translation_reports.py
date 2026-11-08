import uuid

import pytest_asyncio
from sqlalchemy import select

from app.models import Message, MessageTranslation, TranslationReport
from conftest import signup


async def _chat_with_a_translated_message(client, session):
    text = f"Договір {uuid.uuid4().hex[:8]} підписано"
    author_id, author_auth = await signup(client, "Author")
    reader_id, reader_auth = await signup(client, "Reader")
    await client.patch("/api/users/me", json={"reading_language": "en"}, headers=reader_auth)
    chat = (
        await client.post("/api/chats", json={"user_id": reader_id}, headers=author_auth)
    ).json()

    message = Message(
        chat_id=uuid.UUID(chat["id"]),
        sender_id=uuid.UUID(author_id),
        source_lang="uk",
        original_text=text,
        style="business",
    )
    session.add(message)
    await session.flush()
    session.add(
        MessageTranslation(
            message_id=message.id,
            target_lang="en",
            translated_text="The contract is signed",
            provider="claude",
            model="claude-haiku-4-5",
        )
    )
    await session.commit()
    return dict(
        chat_id=chat["id"],
        message_id=str(message.id),
        original_text=text,
        author_auth=author_auth,
        reader_auth=reader_auth,
    )


@pytest_asyncio.fixture
async def conversation(client, session):
    return await _chat_with_a_translated_message(client, session)


async def _report(client, auth, message_id, comment=None):
    return await client.post(
        f"/api/messages/{message_id}/translation-report",
        json={"comment": comment},
        headers=auth,
    )


async def _queue(client, auth, conversation, status="new"):
    rows = (
        await client.get(f"/api/admin/translation-reports?status={status}", headers=auth)
    ).json()
    return [row for row in rows if row["original_text"] == conversation["original_text"]]


async def test_a_reader_reports_the_translation_they_were_shown(client, admin, conversation):
    _, admin_auth = admin

    sent = await _report(client, conversation["reader_auth"], conversation["message_id"], "Не той тон")

    assert sent.status_code == 204
    [row] = await _queue(client, admin_auth, conversation)
    assert row["original_text"] == conversation["original_text"]
    assert row["translated_text"] == "The contract is signed"
    assert (row["source_lang"], row["target_lang"], row["style"]) == ("uk", "en", "business")
    assert row["comment"] == "Не той тон"


async def test_a_report_carries_nobody_s_name_number_or_account(client, admin, conversation):
    _, admin_auth = admin
    await _report(client, conversation["reader_auth"], conversation["message_id"], "Погано")

    [row] = await _queue(client, admin_auth, conversation)

    assert set(row) == {
        "id",
        "source_lang",
        "target_lang",
        "style",
        "original_text",
        "translated_text",
        "comment",
        "created_at",
        "reviewed_at",
    }


async def test_a_stranger_to_the_chat_cannot_report_its_messages(client, conversation):
    _, outsider_auth = await signup(client, "Outsider")

    refused = await _report(client, outsider_auth, conversation["message_id"])

    assert refused.status_code == 404


async def test_nobody_reports_their_own_message(client, conversation):
    refused = await _report(client, conversation["author_auth"], conversation["message_id"])

    assert refused.status_code == 409


async def test_a_message_with_no_translation_has_nothing_to_report(client, session):
    made = await _chat_with_a_translated_message(client, session)
    await session.execute(
        MessageTranslation.__table__.delete().where(
            MessageTranslation.message_id == uuid.UUID(made["message_id"])
        )
    )
    await session.commit()

    refused = await _report(client, made["reader_auth"], made["message_id"])

    assert refused.status_code == 409


async def test_reporting_twice_replaces_the_comment_instead_of_queueing_twice(
    client, admin, session, conversation
):
    _, admin_auth = admin
    await _report(client, conversation["reader_auth"], conversation["message_id"], "Перша спроба")

    await _report(client, conversation["reader_auth"], conversation["message_id"], "Насправді ось що")

    rows = await _queue(client, admin_auth, conversation)
    assert [row["comment"] for row in rows] == ["Насправді ось що"]
    assert len((await session.scalars(select(TranslationReport))).all()) == 1


async def test_a_second_report_comes_back_to_the_queue_after_review(client, admin, conversation):
    _, admin_auth = admin
    await _report(client, conversation["reader_auth"], conversation["message_id"], "Перша")
    [row] = await _queue(client, admin_auth, conversation)
    await client.patch(f"/api/admin/translation-reports/{row['id']}", headers=admin_auth)

    await _report(client, conversation["reader_auth"], conversation["message_id"], "Знову")

    assert [r["comment"] for r in await _queue(client, admin_auth, conversation)] == ["Знову"]
    assert await _queue(client, admin_auth, conversation, "reviewed") == []


async def test_the_reported_text_survives_an_edit_of_the_message(
    client, admin, session, conversation
):
    _, admin_auth = admin
    await _report(client, conversation["reader_auth"], conversation["message_id"], "Погано")

    edited = await client.patch(
        f"/api/chats/{conversation['chat_id']}/messages/{conversation['message_id']}",
        json={"text": "Договір не підписано"},
        headers=conversation["author_auth"],
    )

    assert edited.status_code == 200
    message = await session.get(Message, uuid.UUID(conversation["message_id"]))
    assert message.original_text == "Договір не підписано"
    [row] = await _queue(client, admin_auth, conversation)
    assert row["translated_text"] == "The contract is signed"


async def test_a_comment_longer_than_the_field_is_refused(client, conversation):
    refused = await _report(client, conversation["reader_auth"], conversation["message_id"], "я" * 501)

    assert refused.status_code == 422


async def test_a_blank_comment_is_no_comment(client, admin, conversation):
    _, admin_auth = admin

    await _report(client, conversation["reader_auth"], conversation["message_id"], "   ")

    [row] = await _queue(client, admin_auth, conversation)
    assert row["comment"] is None


async def test_reviewing_moves_a_report_out_of_the_queue(client, admin, conversation):
    _, admin_auth = admin
    await _report(client, conversation["reader_auth"], conversation["message_id"], "Погано")
    [row] = await _queue(client, admin_auth, conversation)

    reviewed = await client.patch(
        f"/api/admin/translation-reports/{row['id']}", headers=admin_auth
    )

    assert reviewed.status_code == 204
    assert await _queue(client, admin_auth, conversation) == []
    [done] = await _queue(client, admin_auth, conversation, "reviewed")
    assert done["id"] == row["id"] and done["reviewed_at"] is not None


async def test_reviewing_a_report_that_is_not_there(client, admin):
    _, admin_auth = admin

    missing = await client.patch(
        f"/api/admin/translation-reports/{uuid.uuid4()}", headers=admin_auth
    )

    assert missing.status_code == 404


async def test_the_reports_screen_is_for_administrators_only(client, conversation):
    _, auth = await signup(client, "Nosy")

    assert (await client.get("/api/admin/translation-reports", headers=auth)).status_code == 403
    assert (
        await client.patch(f"/api/admin/translation-reports/{uuid.uuid4()}", headers=auth)
    ).status_code == 403


async def test_the_reports_screen_stays_open_when_sign_up_is(client, admin, monkeypatch):
    from app.core.config import settings

    _, admin_auth = admin
    monkeypatch.setattr(settings, "invite_only", False)

    assert (
        await client.get("/api/admin/translation-reports", headers=admin_auth)
    ).status_code == 200
