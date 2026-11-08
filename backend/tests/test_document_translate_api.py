import asyncio
import datetime as dt
import uuid
import zipfile
from io import BytesIO
from urllib.parse import quote, unquote

import pytest
import pytest_asyncio
from sqlalchemy import delete, select

from app.api import deps
from app.main import app
from app.core.config import settings
from app.models import Attachment, DocumentTranslation, Message, MessageTranslation
from app.services import queue
from app.services import usage
from app.services.documents import ordering
from app.services.media import DOCX

from conftest import signup

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def docx_bytes(text: str = "привіт") -> bytes:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr(
            "word/document.xml",
            f'<w:document xmlns:w="{W}"><w:body><w:p><w:r><w:t>{text}</w:t>'
            "</w:r></w:p></w:body></w:document>",
        )
    return buffer.getvalue()


DOCX_BYTES = docx_bytes()


@pytest_asyncio.fixture(autouse=True)
async def empty_queue():
    await queue.redis_client.delete(queue.DOCUMENT_QUEUE, queue.DOCUMENT_PROCESSING)
    yield
    await queue.redis_client.delete(queue.DOCUMENT_QUEUE, queue.DOCUMENT_PROCESSING)


@pytest_asyncio.fixture(autouse=True)
async def spend_nothing_lasting(session):
    yield
    await session.execute(
        delete(DocumentTranslation).where(DocumentTranslation.storage_key.like("spent/%"))
    )
    await session.commit()


async def _queued() -> list[str]:
    return await queue.redis_client.lrange(queue.DOCUMENT_QUEUE, 0, -1)


async def _upload(client, headers, body=DOCX_BYTES, content_type=DOCX, name="contract.docx"):
    response = await client.post(
        "/api/attachments",
        content=body,
        headers={**headers, "content-type": content_type, "x-file-name": quote(name)},
    )
    return response.json()["id"]


async def _attach(session, attachment_id: str, chat_id: str, sender_id: str) -> Message:
    message = Message(
        chat_id=uuid.UUID(chat_id),
        sender_id=uuid.UUID(sender_id),
        source_lang="uk",
        original_text="",
    )
    session.add(message)
    await session.flush()
    attachment = await session.get(Attachment, uuid.UUID(attachment_id))
    attachment.message_id = message.id
    await session.commit()
    return message


async def _rows(session, attachment_id: str) -> list[DocumentTranslation]:
    session.expire_all()
    return list(
        await session.scalars(
            select(DocumentTranslation).where(
                DocumentTranslation.attachment_id == uuid.UUID(attachment_id)
            )
        )
    )


async def _sent_document(client, session, reading_language: str = "en"):
    """A docx sitting on a message in a chat between two people, and the reader's auth."""
    sender_id, sender = await signup(client, "Sender")
    reader_id, reader = await signup(client, "Reader")
    await client.patch("/api/users/me", json={"reading_language": reading_language}, headers=reader)
    chat_id = (
        await client.post("/api/chats", json={"user_id": reader_id}, headers=sender)
    ).json()["id"]
    attachment_id = await _upload(client, sender)
    await _attach(session, attachment_id, chat_id, sender_id)
    return attachment_id, reader, chat_id


async def test_a_reader_orders_a_document_in_their_own_language(client, session):
    attachment_id, reader, _ = await _sent_document(client, session, "fr")

    response = await client.post(f"/api/attachments/{attachment_id}/translate", headers=reader)

    assert response.status_code == 202
    assert response.json() == {
        "status": "pending",
        "target_lang": "fr",
        "file_name": None,
        "content_type": None,
        "failure": None,
    }
    rows = await _rows(session, attachment_id)
    assert [str(row.id) for row in rows] == await _queued()


async def test_the_language_comes_from_the_account_and_not_the_request(client, session):
    attachment_id, reader, _ = await _sent_document(client, session, "fr")

    response = await client.post(
        f"/api/attachments/{attachment_id}/translate",
        json={"target_lang": "de", "reading_language": "de"},
        headers=reader,
    )

    assert response.json()["target_lang"] == "fr"


async def test_someone_outside_the_chat_is_told_nothing_exists(client, session):
    attachment_id, _, _ = await _sent_document(client, session)
    _, outsider = await signup(client, "Outsider")

    response = await client.post(f"/api/attachments/{attachment_id}/translate", headers=outsider)

    assert response.status_code == 404
    assert await _rows(session, attachment_id) == []
    assert await _queued() == []


async def test_pressing_twice_orders_one_translation(client, session):
    attachment_id, reader, _ = await _sent_document(client, session)

    first = await client.post(f"/api/attachments/{attachment_id}/translate", headers=reader)
    second = await client.post(f"/api/attachments/{attachment_id}/translate", headers=reader)

    assert (first.status_code, second.status_code) == (202, 202)
    assert len(await _rows(session, attachment_id)) == 1
    assert len(await _queued()) == 1


async def test_two_presses_in_the_same_instant_order_one_translation(client, session, monkeypatch):
    sender_id, sender = await signup(client, "Sender")
    first_id, first = await signup(client, "First")
    second_id, second = await signup(client, "Second")
    for reader in (first, second):
        await client.patch("/api/users/me", json={"reading_language": "de"}, headers=reader)
    chat_id = (
        await client.post(
            "/api/chats/group",
            json={"user_ids": [first_id, second_id], "title": "Contracts"},
            headers=sender,
        )
    ).json()["id"]
    attachment_id = await _upload(client, sender)
    await _attach(session, attachment_id, chat_id, sender_id)
    monkeypatch.delitem(app.dependency_overrides, deps.get_session)

    answers = await asyncio.gather(
        *(client.post(f"/api/attachments/{attachment_id}/translate", headers=who) for who in (first, second))
    )

    assert [answer.status_code for answer in answers] == [202, 202]
    assert len(await _rows(session, attachment_id)) == 1
    assert len(await _queued()) == 1, "the same file was queued, and paid for, twice"


async def test_two_people_reading_the_same_language_pay_once(client, session):
    sender_id, sender = await signup(client, "Sender")
    first_id, first = await signup(client, "First")
    second_id, second = await signup(client, "Second")
    for reader in (first, second):
        await client.patch("/api/users/me", json={"reading_language": "de"}, headers=reader)
    chat_id = (
        await client.post(
            "/api/chats/group",
            json={"user_ids": [first_id, second_id], "title": "Contracts"},
            headers=sender,
        )
    ).json()["id"]
    attachment_id = await _upload(client, sender)
    await _attach(session, attachment_id, chat_id, sender_id)

    codes = [
        (await client.post(f"/api/attachments/{attachment_id}/translate", headers=who)).status_code
        for who in (first, second)
    ]

    assert codes == [202, 202], "both are in the chat and both may ask"
    assert len(await _rows(session, attachment_id)) == 1
    assert len(await _queued()) == 1


async def test_a_finished_translation_is_not_ordered_again(client, session):
    attachment_id, reader, _ = await _sent_document(client, session)
    await client.post(f"/api/attachments/{attachment_id}/translate", headers=reader)
    row = (await _rows(session, attachment_id))[0]
    row.status = "done"
    await session.commit()
    await queue.redis_client.delete(queue.DOCUMENT_QUEUE)

    response = await client.post(f"/api/attachments/{attachment_id}/translate", headers=reader)

    assert response.json()["status"] == "done"
    assert await _queued() == []


async def test_a_translation_that_failed_can_be_ordered_again(client, session):
    attachment_id, reader, _ = await _sent_document(client, session)
    await client.post(f"/api/attachments/{attachment_id}/translate", headers=reader)
    row = (await _rows(session, attachment_id))[0]
    row.status = "failed"
    row.failure = "document_unreadable"
    await session.commit()
    await queue.redis_client.delete(queue.DOCUMENT_QUEUE)

    response = await client.post(f"/api/attachments/{attachment_id}/translate", headers=reader)

    assert response.json()["status"] == "pending"
    assert response.json()["failure"] is None, "a new attempt still blaming the old one"
    assert len(await _rows(session, attachment_id)) == 1
    assert await _queued() == [str(row.id)]


async def test_a_file_we_cannot_read_is_refused_before_anything_is_ordered(client, session):
    sender_id, sender = await signup(client, "Sender")
    reader_id, reader = await signup(client, "Reader")
    chat_id = (
        await client.post("/api/chats", json={"user_id": reader_id}, headers=sender)
    ).json()["id"]
    from conftest import tiny_jpeg

    attachment_id = await _upload(client, sender, tiny_jpeg(), "image/jpeg", "photo.jpg")
    await _attach(session, attachment_id, chat_id, sender_id)

    response = await client.post(f"/api/attachments/{attachment_id}/translate", headers=reader)

    assert response.status_code == 415
    assert await _rows(session, attachment_id) == []


async def test_a_file_nobody_has_sent_yet_cannot_be_ordered(client, session):
    _, owner = await signup(client, "Owner")
    attachment_id = await _upload(client, owner)

    response = await client.post(f"/api/attachments/{attachment_id}/translate", headers=owner)

    assert response.status_code == 400
    assert await _rows(session, attachment_id) == []


async def test_a_queue_that_will_not_take_it_leaves_the_file_askable(client, session, monkeypatch):
    attachment_id, reader, _ = await _sent_document(client, session)

    async def refuse(translation_id):
        raise RuntimeError("redis is unreachable")

    monkeypatch.setattr(ordering, "enqueue_document", refuse)

    response = await client.post(f"/api/attachments/{attachment_id}/translate", headers=reader)

    assert response.status_code == 503
    assert [row.status for row in await _rows(session, attachment_id)] == ["failed"]


async def test_signing_in_is_required(client, session):
    attachment_id, _, _ = await _sent_document(client, session)

    response = await client.post(f"/api/attachments/{attachment_id}/translate")

    assert response.status_code == 401


async def test_the_most_expensive_button_is_rate_limited(client, session, monkeypatch):
    monkeypatch.setattr(deps, "DOCUMENT_TRANSLATE_MAX", 2)
    attachment_id, reader, _ = await _sent_document(client, session)

    codes = [
        (await client.post(f"/api/attachments/{attachment_id}/translate", headers=reader)).status_code
        for _ in range(3)
    ]

    assert codes == [202, 202, 429]


@pytest.mark.parametrize("status", ["pending", "done"])
async def test_the_row_is_never_duplicated_whatever_state_it_is_in(client, session, status):
    attachment_id, reader, _ = await _sent_document(client, session)
    await client.post(f"/api/attachments/{attachment_id}/translate", headers=reader)
    row = (await _rows(session, attachment_id))[0]
    row.status = status
    await session.commit()

    await client.post(f"/api/attachments/{attachment_id}/translate", headers=reader)

    assert len(await _rows(session, attachment_id)) == 1


async def _finish(session, attachment_id: str, target_lang: str, name="contract.en.docx"):
    row = await session.scalar(
        select(DocumentTranslation).where(
            DocumentTranslation.attachment_id == uuid.UUID(attachment_id),
            DocumentTranslation.target_lang == target_lang,
        )
    )
    row.status = "done"
    row.storage_key = f"doc/{uuid.uuid4().hex}.docx"
    row.file_name = name
    row.content_type = DOCX
    row.size_bytes = 900
    await session.commit()
    return row


def _disposition(response) -> str:
    return unquote(response.headers["location"].split("disposition=")[1])


async def test_a_finished_translation_is_handed_over_for_saving(client, session):
    attachment_id, reader, _ = await _sent_document(client, session, "en")
    await client.post(f"/api/attachments/{attachment_id}/translate", headers=reader)
    row = await _finish(session, attachment_id, "en")

    response = await client.get(f"/api/attachments/{attachment_id}/translated", headers=reader)

    assert response.status_code == 302
    assert response.headers["location"].startswith(f"memory://{row.storage_key}")
    assert response.headers["cache-control"] == "no-store"


async def test_the_download_carries_the_name_the_language_is_in(client, session):
    attachment_id, reader, _ = await _sent_document(client, session, "en")
    await client.post(f"/api/attachments/{attachment_id}/translate", headers=reader)
    await _finish(session, attachment_id, "en", name="Договір.en.docx")

    response = await client.get(f"/api/attachments/{attachment_id}/translated", headers=reader)

    disposition = _disposition(response)
    assert disposition.startswith("attachment; filename*=UTF-8''")
    assert unquote(disposition.split("''")[1]) == "Договір.en.docx"


async def test_someone_outside_the_chat_cannot_fetch_the_translation(client, session):
    attachment_id, reader, _ = await _sent_document(client, session, "en")
    await client.post(f"/api/attachments/{attachment_id}/translate", headers=reader)
    await _finish(session, attachment_id, "en")
    _, outsider = await signup(client, "Outsider")

    response = await client.get(f"/api/attachments/{attachment_id}/translated", headers=outsider)

    assert response.status_code == 404


async def test_a_translation_still_being_made_says_exactly_that(client, session):
    attachment_id, reader, _ = await _sent_document(client, session, "en")
    await client.post(f"/api/attachments/{attachment_id}/translate", headers=reader)

    response = await client.get(f"/api/attachments/{attachment_id}/translated", headers=reader)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "document_not_ready"


async def test_a_translation_that_failed_says_something_different(client, session):
    attachment_id, reader, _ = await _sent_document(client, session, "en")
    await client.post(f"/api/attachments/{attachment_id}/translate", headers=reader)
    row = (await _rows(session, attachment_id))[0]
    row.status = "failed"
    await session.commit()

    response = await client.get(f"/api/attachments/{attachment_id}/translated", headers=reader)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "document_failed"


async def _group_with_a_document(client, session, **languages):
    sender_id, sender = await signup(client, "Sender")
    people = {}
    for name, language in languages.items():
        person_id, auth = await signup(client, name)
        await client.patch("/api/users/me", json={"reading_language": language}, headers=auth)
        people[name] = (person_id, auth)
    chat_id = (
        await client.post(
            "/api/chats/group",
            json={"user_ids": [pid for pid, _ in people.values()], "title": "Contracts"},
            headers=sender,
        )
    ).json()["id"]

    async def add_file(name: str) -> str:
        attachment_id = await _upload(client, sender, name=name)
        await _attach(session, attachment_id, chat_id, sender_id)
        return attachment_id

    return add_file, {name: auth for name, (_, auth) in people.items()}


async def test_a_reader_whose_own_language_was_never_ordered_has_no_file(client, session):
    add_file, who = await _group_with_a_document(client, session, french="fr", german="de")
    attachment_id = await add_file("Договір.docx")
    await client.post(f"/api/attachments/{attachment_id}/translate", headers=who["french"])
    await _finish(session, attachment_id, "fr")

    response = await client.get(
        f"/api/attachments/{attachment_id}/translated", headers=who["german"]
    )

    assert response.status_code == 404, "in the chat, can see the file, reads another language"


async def test_the_language_is_the_readers_own(client, session):
    attachment_id, reader, _ = await _sent_document(client, session, "fr")
    await client.post(f"/api/attachments/{attachment_id}/translate", headers=reader)
    row = await _finish(session, attachment_id, "fr")

    response = await client.get(f"/api/attachments/{attachment_id}/translated", headers=reader)

    assert response.headers["location"].startswith(f"memory://{row.storage_key}")


async def test_naming_someone_elses_language_cannot_tell_you_it_exists(client, session):
    add_file, who = await _group_with_a_document(client, session, french="fr", german="de")
    translated_id = await add_file("один.docx")
    untouched_id = await add_file("інший.docx")
    await client.post(f"/api/attachments/{translated_id}/translate", headers=who["french"])
    await _finish(session, translated_id, "fr")

    asked = [
        await client.get(f"/api/attachments/{one}/translated?lang=fr", headers=who["german"])
        for one in (translated_id, untouched_id)
    ]

    assert [r.status_code for r in asked] == [404, 404]
    assert asked[0].json() == asked[1].json(), "the answers differ, so they say something"


async def test_signing_in_is_required_to_fetch_a_translation(client, session):
    attachment_id, _, _ = await _sent_document(client, session)

    response = await client.get(f"/api/attachments/{attachment_id}/translated")

    assert response.status_code == 401


BIG_SPEND = {"model": "claude-sonnet-5", "input_tokens": 4_000_000, "output_tokens": 4_000_000}


async def _ceiling_above_today(session, monkeypatch, headroom: float) -> None:
    spent = await usage.spent_today(session)
    monkeypatch.setattr(settings, "document_daily_budget_usd", spent + headroom)


async def _already_spent(session, attachment_id: str, target_lang: str, **spend):
    row = DocumentTranslation(
        attachment_id=uuid.UUID(attachment_id),
        target_lang=target_lang,
        status="done",
        storage_key=f"spent/{uuid.uuid4().hex}.docx",
        **(spend or BIG_SPEND),
    )
    session.add(row)
    await session.commit()
    return row


async def test_the_button_stops_when_the_company_has_spent_the_day(client, session, monkeypatch):
    attachment_id, reader, _ = await _sent_document(client, session, "en")
    other_id = await _upload(client, reader, name="інший.docx")
    await _ceiling_above_today(session, monkeypatch, 1.0)
    await _already_spent(session, other_id, "uk")

    response = await client.post(f"/api/attachments/{attachment_id}/translate", headers=reader)

    assert response.status_code == 429
    assert response.json()["error"]["code"] == "translation_budget_spent"
    assert await _rows(session, attachment_id) == []
    assert await _queued() == []


async def test_a_day_within_the_budget_is_not_stopped(client, session, monkeypatch):
    attachment_id, reader, _ = await _sent_document(client, session, "en")
    other_id = await _upload(client, reader, name="інший.docx")
    await _already_spent(
        session, other_id, "uk", model="claude-sonnet-5", input_tokens=100, output_tokens=100
    )
    await _ceiling_above_today(session, monkeypatch, 1.0)

    response = await client.post(f"/api/attachments/{attachment_id}/translate", headers=reader)

    assert response.status_code == 202


@pytest.mark.parametrize("standing", ["pending", "done"])
async def test_work_already_paid_for_is_still_answered_when_the_day_is_spent(
    client, session, monkeypatch, standing
):
    attachment_id, reader, _ = await _sent_document(client, session, "en")
    await client.post(f"/api/attachments/{attachment_id}/translate", headers=reader)
    row = (await _rows(session, attachment_id))[0]
    row.status = standing
    await session.commit()
    other_id = await _upload(client, reader, name="інший.docx")
    await _ceiling_above_today(session, monkeypatch, 1.0)
    await _already_spent(session, other_id, "uk")

    response = await client.post(f"/api/attachments/{attachment_id}/translate", headers=reader)

    assert response.status_code == 202
    assert response.json()["status"] == standing


async def test_trying_a_failed_one_again_does_meet_the_budget(client, session, monkeypatch):
    attachment_id, reader, _ = await _sent_document(client, session, "en")
    await client.post(f"/api/attachments/{attachment_id}/translate", headers=reader)
    row = (await _rows(session, attachment_id))[0]
    row.status = "failed"
    await session.commit()
    other_id = await _upload(client, reader, name="інший.docx")
    await _ceiling_above_today(session, monkeypatch, 1.0)
    await _already_spent(session, other_id, "uk")

    response = await client.post(f"/api/attachments/{attachment_id}/translate", headers=reader)

    assert response.status_code == 429
    assert (await _rows(session, attachment_id))[0].status == "failed", "still askable tomorrow"


async def test_what_was_spent_before_today_does_not_count(client, session, monkeypatch):
    attachment_id, reader, _ = await _sent_document(client, session, "en")
    other_id = await _upload(client, reader, name="інший.docx")
    await _ceiling_above_today(session, monkeypatch, 1.0)
    yesterday = await _already_spent(session, other_id, "uk")
    yesterday.created_at = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1, hours=1)
    await session.commit()

    response = await client.post(f"/api/attachments/{attachment_id}/translate", headers=reader)

    assert response.status_code == 202


async def test_a_model_with_no_price_is_not_counted_as_free(client, session, monkeypatch):
    attachment_id, reader, _ = await _sent_document(client, session, "en")
    other_id = await _upload(client, reader, name="інший.docx")
    await _ceiling_above_today(session, monkeypatch, 1.0)
    await _already_spent(
        session,
        other_id,
        "uk",
        model="some-model-nobody-priced",
        input_tokens=4_000_000,
        output_tokens=4_000_000,
    )

    response = await client.post(f"/api/attachments/{attachment_id}/translate", headers=reader)

    assert response.status_code == 429


async def test_a_ceiling_of_zero_means_no_ceiling(client, session, monkeypatch):
    attachment_id, reader, _ = await _sent_document(client, session, "en")
    other_id = await _upload(client, reader, name="інший.docx")
    await _already_spent(session, other_id, "uk")
    monkeypatch.setattr(settings, "document_daily_budget_usd", 0.0)

    response = await client.post(f"/api/attachments/{attachment_id}/translate", headers=reader)

    assert response.status_code == 202


async def test_message_translations_are_not_charged_to_the_document_budget(
    client, session, monkeypatch
):
    attachment_id, reader, _ = await _sent_document(client, session, "en")
    await _ceiling_above_today(session, monkeypatch, 1.0)
    message = Message(
        chat_id=uuid.UUID(
            str((await session.get(Attachment, uuid.UUID(attachment_id))).message_id)
        ),
        sender_id=uuid.uuid4(),
        source_lang="uk",
        original_text="",
    )
    session.add(
        MessageTranslation(
            message_id=(await session.get(Attachment, uuid.UUID(attachment_id))).message_id,
            target_lang="fr",
            translated_text="x",
            provider="mock",
            model="claude-sonnet-5",
            input_tokens=4_000_000,
            output_tokens=4_000_000,
        )
    )
    await session.commit()
    del message

    response = await client.post(f"/api/attachments/{attachment_id}/translate", headers=reader)

    assert response.status_code == 202
