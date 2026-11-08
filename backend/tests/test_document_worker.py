import datetime as dt
import time
import uuid
import zipfile
from io import BytesIO

import pytest
from sqlalchemy import delete, select

from app.core.config import settings
from app.db.session import SessionLocal
from app.models import Attachment, Chat, ChatMember, DocumentTranslation, Message, User
from app.services import documents as document_package
from app.services import queue
from app.services.documents import limits as document_limits
from app.services import usage
from app.services.documents import ordering, worker
from app.services.media import DOCX
from app.services.storage.factory import object_store
from app.services.translation import documents as document_batches
from app.services.translation.base import TranslationResult
from app.services.translation.prompts import number_units, read_numbered

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def docx_bytes(*paragraphs: str) -> bytes:
    body = "".join(f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>" for text in paragraphs)
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr(
            "word/document.xml",
            f'<w:document xmlns:w="{W}"><w:body>{body}</w:body></w:document>',
        )
    return buffer.getvalue()


def texts(data: bytes) -> list[str]:
    return [unit.text for unit in document_package.extract(DOCX, data).units]


class _Upper:
    async def translate(self, req):
        lines = [line.upper() for line in read_numbered(req.text)]
        return TranslationResult(
            text=number_units(lines),
            provider="fake",
            model="fake-model",
            input_tokens=11,
            output_tokens=22,
        )


class _WatchesTheRow(_Upper):
    def __init__(self, translation_id):
        self.translation_id = translation_id
        self.status_during = None

    async def translate(self, req):
        async with SessionLocal() as watching:
            row = await watching.get(DocumentTranslation, self.translation_id)
            self.status_during = row.status
        return await super().translate(req)


class _Explodes:
    async def translate(self, req):
        raise RuntimeError("provider is down")


_TWO_BATCHES = document_batches._BATCH_UNITS + 1


class _FailsTheSecondBatch(_Upper):
    def __init__(self):
        self.calls = 0

    async def translate(self, req):
        self.calls += 1
        if self.calls == 1:
            return await super().translate(req)
        raise RuntimeError("provider is down now")


async def _setup(session, key: str = "", reading_language: str = "en"):
    key = key or f"att/{uuid.uuid4()}.docx"
    owner = User(display_name="Owner", reading_language="uk")
    reader = User(display_name="Reader", reading_language=reading_language)
    session.add_all([owner, reader])
    await session.flush()

    chat = Chat(type="direct")
    session.add(chat)
    await session.flush()
    session.add_all(
        [
            ChatMember(chat_id=chat.id, user_id=owner.id),
            ChatMember(chat_id=chat.id, user_id=reader.id),
        ]
    )
    message = Message(chat_id=chat.id, sender_id=owner.id, source_lang="uk", original_text="")
    session.add(message)
    await session.flush()

    attachment = Attachment(
        owner_id=owner.id,
        message_id=message.id,
        kind="file",
        storage_key=key,
        file_name="contract.docx",
        content_type=DOCX,
        size_bytes=1000,
    )
    session.add(attachment)
    await session.flush()

    row = DocumentTranslation(attachment_id=attachment.id, target_lang="en", status="pending")
    session.add(row)
    await session.commit()
    return attachment, row, reader


async def _stored(session, translation_id) -> DocumentTranslation:
    session.expire_all()
    return await session.scalar(
        select(DocumentTranslation).where(DocumentTranslation.id == translation_id)
    )


@pytest.fixture(autouse=True)
def empty_store():
    object_store().objects.clear()
    yield
    object_store().objects.clear()


async def test_a_document_comes_back_translated(session):
    attachment, row, _ = await _setup(session)
    await object_store().put(attachment.storage_key, docx_bytes("привіт", "бувай"), DOCX)

    await worker.translate_document(row.id, _Upper())

    stored = await _stored(session, row.id)
    assert stored.status == "done"
    assert texts(await object_store().get(stored.storage_key)) == ["ПРИВІТ", "БУВАЙ"]


async def test_the_translated_file_is_named_after_its_language(session):
    attachment, row, _ = await _setup(session)
    await object_store().put(attachment.storage_key, docx_bytes("привіт"), DOCX)

    await worker.translate_document(row.id, _Upper())

    assert (await _stored(session, row.id)).file_name == "contract.en.docx"


async def test_what_it_spent_is_written_down(session):
    attachment, row, _ = await _setup(session)
    await object_store().put(attachment.storage_key, docx_bytes("привіт"), DOCX)

    await worker.translate_document(row.id, _Upper())

    stored = await _stored(session, row.id)
    assert (stored.model, stored.input_tokens, stored.output_tokens) == ("fake-model", 11, 22)


async def test_a_file_that_is_no_longer_in_the_store_fails_the_row(session):
    _, row, _ = await _setup(session)

    await worker.translate_document(row.id, _Upper())

    assert (await _stored(session, row.id)).status == "failed"


async def test_a_file_that_is_not_a_document_fails_the_row(session):
    attachment, row, _ = await _setup(session)
    await object_store().put(attachment.storage_key, b"not a docx at all", DOCX)

    await worker.translate_document(row.id, _Upper())

    assert (await _stored(session, row.id)).status == "failed"


async def test_a_provider_that_is_down_is_a_failure_not_a_copy(session):
    attachment, row, _ = await _setup(session)
    await object_store().put(attachment.storage_key, docx_bytes("привіт", "бувай"), DOCX)
    before = set(object_store().objects)

    await worker.translate_document(row.id, _Explodes())

    stored = await _stored(session, row.id)
    assert stored.status == "failed"
    assert stored.failure is None, "a provider outage blamed on the file cannot be retried"
    assert stored.storage_key is None
    assert set(object_store().objects) == before, "a copy of the original was stored anyway"


async def test_one_paragraph_nobody_could_translate_is_still_a_document(session):
    attachment, row, _ = await _setup(session)
    await object_store().put(
        attachment.storage_key,
        docx_bytes(*[f"абзац {n}" for n in range(_TWO_BATCHES)]),
        DOCX,
    )

    await worker.translate_document(row.id, _FailsTheSecondBatch())

    stored = await _stored(session, row.id)
    assert stored.status == "done"
    came_back = texts(await object_store().get(stored.storage_key))
    assert came_back[0] == "АБЗАЦ 0", "the first batch was translated"
    assert came_back[-1] == f"абзац {_TWO_BATCHES - 1}", "the second kept its own words"


async def test_a_store_that_refuses_the_result_leaves_nothing_behind(session, monkeypatch):
    attachment, row, _ = await _setup(session)
    await object_store().put(attachment.storage_key, docx_bytes("привіт"), DOCX)

    async def refuse(key, data, content_type):
        raise RuntimeError("the bucket is full")

    monkeypatch.setattr(object_store(), "put", refuse)

    await worker.translate_document(row.id, _Upper())

    stored = await _stored(session, row.id)
    assert stored.status == "failed" and stored.storage_key is None


async def test_a_database_that_refuses_the_row_takes_the_stored_file_back(session, monkeypatch):
    attachment, row, _ = await _setup(session)
    await object_store().put(attachment.storage_key, docx_bytes("привіт"), DOCX)
    before = set(object_store().objects)

    calls = {"n": 0}
    real = worker._record

    async def refuse_once(translation_id, status, spent, **artefact):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("the database went away")
        await real(translation_id, status, spent, **artefact)

    monkeypatch.setattr(worker, "_record", refuse_once)

    await worker.translate_document(row.id, _Upper())

    assert set(object_store().objects) == before, "the bytes outlived the row that named them"
    assert (await _stored(session, row.id)).status == "failed"


async def test_a_second_attempt_reuses_the_row_rather_than_making_another(session):
    attachment, row, _ = await _setup(session)
    attachment_id = attachment.id
    await object_store().put(attachment.storage_key, docx_bytes("привіт"), DOCX)
    await worker.translate_document(row.id, _Explodes())

    await worker.translate_document(row.id, _Upper())

    session.expire_all()
    rows = list(
        await session.scalars(
            select(DocumentTranslation).where(
                DocumentTranslation.attachment_id == attachment_id
            )
        )
    )
    assert len(rows) == 1
    assert (await _stored(session, row.id)).status == "done"


async def test_a_translation_whose_file_was_deleted_gives_up(session):
    attachment, row, _ = await _setup(session)
    await session.delete(attachment)
    await session.commit()

    await worker.translate_document(row.id, _Upper())

    kept = await _stored(session, row.id)
    assert kept.attachment_id is None, "the row is the bill and outlives the file"
    assert kept.status == "failed"


async def test_a_translation_row_that_is_gone_is_not_an_error(session):
    await worker.translate_document(uuid.uuid4(), _Upper())


async def test_the_people_who_read_that_language_are_told(session, monkeypatch):
    attachment, row, reader = await _setup(session)
    await object_store().put(attachment.storage_key, docx_bytes("привіт"), DOCX)
    sent: list[tuple] = []

    async def capture(user_ids, frame):
        sent.append((list(user_ids), frame))

    monkeypatch.setattr(worker.hub, "send_to_users", capture)

    await worker.translate_document(row.id, _Upper())

    assert sent and sent[0][0] == [reader.id]
    assert sent[0][1]["type"] == "document.translated"


async def test_a_failure_is_announced_too(session, monkeypatch):
    attachment, row, reader = await _setup(session)
    sent: list[dict] = []

    async def capture(user_ids, frame):
        sent.append(frame)

    monkeypatch.setattr(worker.hub, "send_to_users", capture)

    await worker.translate_document(row.id, _Upper())

    assert sent and sent[0]["type"] == "document.translation_failed"


async def test_nobody_reading_that_language_means_no_frame(session, monkeypatch):
    attachment, row, _ = await _setup(session, reading_language="fr")
    await object_store().put(attachment.storage_key, docx_bytes("привіт"), DOCX)
    sent: list[dict] = []

    async def capture(user_ids, frame):
        sent.append(frame)

    monkeypatch.setattr(worker.hub, "send_to_users", capture)

    await worker.translate_document(row.id, _Upper())

    assert sent == []


async def test_a_retry_reads_as_in_flight_while_it_runs(session):
    attachment, row, _ = await _setup(session)
    key = attachment.storage_key
    await worker.translate_document(row.id, _Upper())
    assert (await _stored(session, row.id)).status == "failed"
    await object_store().put(key, docx_bytes("привіт"), DOCX)

    watcher = _WatchesTheRow(row.id)
    await worker.translate_document(row.id, watcher)

    assert watcher.status_during == "pending"


async def test_a_socket_that_will_not_take_the_frame_does_not_undo_the_translation(
    session, monkeypatch
):
    attachment, row, _ = await _setup(session)
    await object_store().put(attachment.storage_key, docx_bytes("привіт"), DOCX)
    provider = _Upper()

    async def refuse(user_ids, frame):
        raise RuntimeError("redis is unreachable")

    monkeypatch.setattr(worker.hub, "send_to_users", refuse)

    await worker.translate_document(row.id, provider)

    assert (await _stored(session, row.id)).status == "done"


async def test_a_database_that_cannot_even_record_the_failure_stays_quiet(session, monkeypatch):
    _, row, _ = await _setup(session)

    async def refuse(translation_id, status, spent, **artefact):
        raise RuntimeError("the database went away")

    monkeypatch.setattr(worker, "_record", refuse)

    await worker.translate_document(row.id, _Upper())


async def test_a_very_long_name_still_fits_the_column(session):
    attachment, row, _ = await _setup(session)
    attachment.file_name = "д" * 255
    await session.commit()
    await object_store().put(attachment.storage_key, docx_bytes("привіт"), DOCX)

    await worker.translate_document(row.id, _Upper())

    stored = await _stored(session, row.id)
    assert stored.status == "done"
    assert len(stored.file_name) <= worker.MAX_FILE_NAME
    assert stored.file_name.endswith(".en.docx")


async def test_a_document_the_queue_gives_up_on_can_be_asked_for_again(session):
    _, row, _ = await _setup(session)
    translation_id = row.id
    await queue.enqueue_document(translation_id)
    try:
        for _ in range(queue.MAX_ATTEMPTS + 1):
            await queue.claim_document(timeout=1)
            await queue.redis_client.hset(
                "queue:documents:started",
                str(translation_id),
                str(time.time() - queue.DOCUMENT_STALE_AFTER_SECONDS - 1),
            )
            await queue.reclaim_stale_documents(on_give_up=worker.abandon)
    finally:
        await queue.redis_client.delete(
            queue.DOCUMENT_QUEUE,
            queue.DOCUMENT_PROCESSING,
            "queue:documents:started",
            "queue:documents:attempts",
        )

    assert (await _stored(session, translation_id)).status == "failed"


async def test_abandoning_a_waiting_document_marks_it_failed(session):
    _, row, _ = await _setup(session)

    await worker.abandon(str(row.id))

    assert (await _stored(session, row.id)).status == "failed"


async def test_abandoning_leaves_a_finished_document_alone(session):
    attachment, row, _ = await _setup(session)
    await object_store().put(attachment.storage_key, docx_bytes("привіт"), DOCX)
    await worker.translate_document(row.id, _Upper())

    await worker.abandon(str(row.id))

    assert (await _stored(session, row.id)).status == "done"


async def test_abandoning_something_that_is_not_there_is_not_an_error(session):
    await worker.abandon(str(uuid.uuid4()))


async def test_a_message_deleted_meanwhile_gets_no_frame(session, monkeypatch):
    attachment, row, _ = await _setup(session)
    await object_store().put(attachment.storage_key, docx_bytes("привіт"), DOCX)
    message = await session.get(Message, attachment.message_id)
    message.deleted_at = dt.datetime.now(dt.timezone.utc)
    await session.commit()
    sent: list[dict] = []

    async def capture(user_ids, frame):
        sent.append(frame)

    monkeypatch.setattr(worker.hub, "send_to_users", capture)

    await worker.translate_document(row.id, _Upper())

    assert (await _stored(session, row.id)).status == "done"
    assert sent == []


async def test_a_name_that_is_only_an_extension_keeps_it(session):
    attachment, row, _ = await _setup(session)
    attachment.file_name = ".notes"
    await session.commit()
    await object_store().put(attachment.storage_key, docx_bytes("привіт"), DOCX)

    await worker.translate_document(row.id, _Upper())

    assert (await _stored(session, row.id)).file_name == ".notes.en.docx"


async def test_the_reaper_tells_the_row_when_the_queue_gives_up(monkeypatch):
    class _Enough(Exception):
        pass

    seen = {}

    async def instantly(seconds):
        return None

    async def capture(on_give_up=None):
        seen["callback"] = on_give_up
        raise _Enough()

    monkeypatch.setattr(worker.asyncio, "sleep", instantly)
    monkeypatch.setattr(worker, "reclaim_stale_documents", capture)

    with pytest.raises(_Enough):
        await worker.reap_stale_documents()

    assert seen["callback"] is worker.abandon


async def _aged(session, row, seconds: int):
    row.updated_at = dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=seconds)
    await session.commit()
    return row


async def test_a_document_the_queue_has_forgotten_is_let_go(session):
    _, row, _ = await _setup(session)
    await _aged(session, row, worker.FORGOTTEN_AFTER_SECONDS + 60)

    await worker.release_forgotten_documents()

    assert (await _stored(session, row.id)).status == "failed"


async def test_a_document_still_waiting_its_turn_is_left_alone(session):
    _, row, _ = await _setup(session)
    translation_id = row.id
    await _aged(session, row, worker.FORGOTTEN_AFTER_SECONDS + 60)
    await queue.enqueue_document(translation_id)
    try:
        await worker.release_forgotten_documents()
    finally:
        await queue.redis_client.delete(queue.DOCUMENT_QUEUE)

    assert (await _stored(session, translation_id)).status == "pending", (
        "a backlog is not a lost queue: one worker takes them one at a time"
    )


async def test_a_document_being_worked_on_right_now_is_left_alone(session):
    _, row, _ = await _setup(session)
    translation_id = row.id
    await _aged(session, row, worker.FORGOTTEN_AFTER_SECONDS + 60)
    await queue.redis_client.rpush(queue.DOCUMENT_PROCESSING, str(translation_id))
    try:
        await worker.release_forgotten_documents()
    finally:
        await queue.redis_client.delete(queue.DOCUMENT_PROCESSING)

    assert (await _stored(session, translation_id)).status == "pending"


async def test_a_document_only_just_ordered_is_left_alone(session):
    _, row, _ = await _setup(session)

    await worker.release_forgotten_documents()

    assert (await _stored(session, row.id)).status == "pending"


@pytest.mark.parametrize("status", ["done", "failed"])
async def test_a_document_that_is_over_is_not_touched(session, status):
    _, row, _ = await _setup(session)
    row.status = status
    await _aged(session, row, worker.FORGOTTEN_AFTER_SECONDS + 60)

    await worker.release_forgotten_documents()

    assert (await _stored(session, row.id)).status == status


async def test_a_forgotten_document_can_be_asked_for_again(session):
    attachment, row, reader = await _setup(session)
    translation_id = row.id
    await _aged(session, row, worker.FORGOTTEN_AFTER_SECONDS + 60)
    await worker.release_forgotten_documents()

    try:
        again = await ordering.request_translation(session, reader, attachment.id)
        queued = await queue.redis_client.lrange(queue.DOCUMENT_QUEUE, 0, -1)
    finally:
        await queue.redis_client.delete(queue.DOCUMENT_QUEUE)

    assert again.id == translation_id, "the money lock still holds; it is the same row"
    assert again.status == "pending"
    assert queued == [str(translation_id)]


async def test_the_reaper_sweeps_what_the_queue_has_forgotten(monkeypatch):
    # The loop is left by its own sleep rather than by the sweep raising, so that a
    # reaper which stopped sweeping fails this test instead of spinning forever.
    class _Enough(BaseException):
        pass

    swept = {"n": 0}
    rounds = {"n": 0}

    async def one_round_only(seconds):
        rounds["n"] += 1
        if rounds["n"] > 1:
            raise _Enough()

    async def nothing_to_reclaim(on_give_up=None):
        return 0

    async def count():
        swept["n"] += 1
        return 0

    monkeypatch.setattr(worker.asyncio, "sleep", one_round_only)
    monkeypatch.setattr(worker, "reclaim_stale_documents", nothing_to_reclaim)
    monkeypatch.setattr(worker, "release_forgotten_documents", count)

    with pytest.raises(_Enough):
        await worker.reap_stale_documents()

    assert swept["n"] == 1


async def test_a_document_that_finishes_mid_sweep_is_not_dragged_back(session, monkeypatch):
    _, row, _ = await _setup(session)
    translation_id = row.id
    await _aged(session, row, worker.FORGOTTEN_AFTER_SECONDS + 60)

    async def finishing_first():
        async with SessionLocal() as other:
            finished = await other.get(DocumentTranslation, translation_id)
            finished.status = "done"
            await other.commit()
        return set()

    monkeypatch.setattr(worker, "documents_in_flight", finishing_first)

    await worker.release_forgotten_documents()

    assert (await _stored(session, translation_id)).status == "done"


async def test_the_frame_says_where_to_put_the_news(session, monkeypatch):
    attachment, row, _ = await _setup(session)
    await object_store().put(attachment.storage_key, docx_bytes("привіт"), DOCX)
    message = await session.get(Message, attachment.message_id)
    chat_id, message_id, attachment_id = message.chat_id, message.id, attachment.id
    sent: list[dict] = []

    async def capture(user_ids, frame):
        sent.append(frame)

    monkeypatch.setattr(worker.hub, "send_to_users", capture)

    await worker.translate_document(row.id, _Upper())

    assert sent[0]["payload"] == {
        "chat_id": str(chat_id),
        "message_id": str(message_id),
        "attachment_id": str(attachment_id),
        "target_lang": "en",
        "file_name": "contract.en.docx",
        "content_type": DOCX,
        "failure": None,
    }


async def test_a_failure_names_no_file_because_there_is_none(session, monkeypatch):
    _, row, _ = await _setup(session)
    sent: list[dict] = []

    async def capture(user_ids, frame):
        sent.append(frame)

    monkeypatch.setattr(worker.hub, "send_to_users", capture)

    await worker.translate_document(row.id, _Upper())

    assert sent[0]["type"] == "document.translation_failed"
    assert sent[0]["payload"]["file_name"] is None
    assert sent[0]["payload"]["content_type"] is None


async def test_everyone_reading_that_language_is_told_not_only_whoever_asked(
    session, monkeypatch
):
    attachment, row, reader = await _setup(session)
    await object_store().put(attachment.storage_key, docx_bytes("привіт"), DOCX)
    second = User(display_name="Second reader", reading_language="en")
    session.add(second)
    await session.flush()
    message = await session.get(Message, attachment.message_id)
    session.add(ChatMember(chat_id=message.chat_id, user_id=second.id))
    await session.commit()
    reader_id, second_id = reader.id, second.id
    sent: list[list] = []

    async def capture(user_ids, frame):
        sent.append(list(user_ids))

    monkeypatch.setattr(worker.hub, "send_to_users", capture)

    await worker.translate_document(row.id, _Upper())

    assert sorted(sent[0], key=str) == sorted([reader_id, second_id], key=str), (
        "the other reader of that language would sit on a spinner until they reloaded"
    )


async def test_a_document_with_no_text_at_all_is_not_blamed_on_the_provider(session):
    attachment, row, _ = await _setup(session)
    await object_store().put(attachment.storage_key, docx_bytes(), DOCX)

    await worker.translate_document(row.id, _Explodes())

    stored = await _stored(session, row.id)
    assert stored.status == "done"
    assert texts(await object_store().get(stored.storage_key)) == []


async def test_a_file_with_no_text_to_read_says_so(session, monkeypatch):
    attachment, row, _ = await _setup(session)
    await object_store().put(attachment.storage_key, b"not a docx at all", DOCX)
    sent: list[dict] = []

    async def capture(user_ids, frame):
        sent.append(frame)

    monkeypatch.setattr(worker.hub, "send_to_users", capture)

    await worker.translate_document(row.id, _Upper())

    assert (await _stored(session, row.id)).failure == "document_unreadable"
    assert sent[0]["payload"]["failure"] == "document_unreadable"


async def test_a_document_too_long_to_translate_says_so(session, monkeypatch):
    attachment, row, _ = await _setup(session)
    await object_store().put(attachment.storage_key, docx_bytes("раз", "два"), DOCX)
    monkeypatch.setattr(document_limits, "MAX_UNITS", 1)
    sent: list[dict] = []

    async def capture(user_ids, frame):
        sent.append(frame)

    monkeypatch.setattr(worker.hub, "send_to_users", capture)

    await worker.translate_document(row.id, _Upper())

    assert (await _stored(session, row.id)).failure == "document_too_large"
    assert sent[0]["payload"]["failure"] == "document_too_large"


async def test_finishing_after_a_refusal_forgets_the_reason(session):
    attachment, row, _ = await _setup(session)
    await object_store().put(attachment.storage_key, docx_bytes("привіт"), DOCX)
    stored = await _stored(session, row.id)
    stored.failure = "document_unreadable"
    await session.commit()

    await worker.translate_document(row.id, _Upper())

    assert (await _stored(session, row.id)).failure is None


class _FileDeletedMeanwhile(_Upper):
    def __init__(self, attachment_id):
        self.attachment_id = attachment_id

    async def translate(self, req):
        async with SessionLocal() as other:
            await other.execute(delete(Attachment).where(Attachment.id == self.attachment_id))
            await other.commit()
        return await super().translate(req)


async def test_a_translation_that_finishes_after_its_file_was_deleted_leaves_no_file(session):
    attachment, row, _ = await _setup(session)
    await object_store().put(attachment.storage_key, docx_bytes("привіт"), DOCX)
    before = set(object_store().objects)

    await worker.translate_document(row.id, _FileDeletedMeanwhile(attachment.id))

    assert set(object_store().objects) - before == set(), "a deleted document's translation was kept"


async def test_a_translation_that_finishes_after_its_file_was_deleted_still_counts(session):
    attachment, row, _ = await _setup(session)
    await object_store().put(attachment.storage_key, docx_bytes("привіт"), DOCX)

    await worker.translate_document(row.id, _FileDeletedMeanwhile(attachment.id))

    stored = await _stored(session, row.id)
    assert stored is not None and stored.input_tokens == 11, "money spent on it went unrecorded"
    assert stored.storage_key is None and stored.file_name is None


async def test_the_budget_is_asked_again_before_the_money_leaves(session, monkeypatch):
    attachment, row, _ = await _setup(session)
    await object_store().put(attachment.storage_key, docx_bytes("привіт"), DOCX)

    calls: list[str] = []

    class _CountsCalls(_Upper):
        async def translate(self, req):
            calls.append(req.target_lang)
            return await super().translate(req)

    async def the_day_is_spent(_session):
        return True

    monkeypatch.setattr(usage, "the_day_is_spent", the_day_is_spent)

    await worker.translate_document(row.id, _CountsCalls())

    stored = await _stored(session, row.id)
    assert calls == [], "the provider was called after the budget was gone"
    assert stored.status == "failed"
    assert stored.failure == "translation_budget_spent"
    assert stored.storage_key is None


async def test_a_document_under_the_budget_is_still_translated(session, monkeypatch):
    attachment, row, _ = await _setup(session)
    await object_store().put(attachment.storage_key, docx_bytes("привіт"), DOCX)

    asked: list[bool] = []
    real = usage.the_day_is_spent

    async def watched(session_):
        answer = await real(session_)
        asked.append(answer)
        return answer

    monkeypatch.setattr(usage, "the_day_is_spent", watched)

    await worker.translate_document(row.id, _Upper())

    assert asked == [False], "the worker never asked, or the ledger was already over"
    assert (await _stored(session, row.id)).status == "done"


async def test_the_reader_is_told_why_it_stopped(session, monkeypatch):
    attachment, row, reader = await _setup(session)
    await object_store().put(attachment.storage_key, docx_bytes("привіт"), DOCX)

    frames: list[dict] = []

    async def capture(user_ids, frame):
        frames.append(frame)

    async def the_day_is_spent(_session):
        return True

    monkeypatch.setattr(usage, "the_day_is_spent", the_day_is_spent)
    monkeypatch.setattr(worker.hub, "send_to_users", capture)

    await worker.translate_document(row.id, _Upper())

    assert [f["type"] for f in frames] == ["document.translation_failed"]
    assert frames[0]["payload"]["failure"] == "translation_budget_spent"


class _Expensive(_Upper):
    async def translate(self, req):
        result = await super().translate(req)
        return TranslationResult(
            text=result.text,
            provider=result.provider,
            model="claude-sonnet-5",
            input_tokens=300_000,
            output_tokens=300_000,
        )


async def test_a_queue_of_orders_stops_one_document_past_the_ceiling(session, monkeypatch):
    already = await usage.spent_today(session)
    monkeypatch.setattr(settings, "document_daily_budget_usd", already + 3.0)

    ordered = []
    for _ in range(4):
        attachment, row, _ = await _setup(session)
        await object_store().put(attachment.storage_key, docx_bytes("привіт"), DOCX)
        ordered.append(row.id)

    for translation_id in ordered:
        await worker.translate_document(translation_id, _Expensive())

    outcomes, reasons = [], []
    for translation_id in ordered:
        row = await _stored(session, translation_id)
        outcomes.append(row.status)
        reasons.append(row.failure)

    assert outcomes == ["done", "failed", "failed", "failed"], (
        "every order queued before the first one finished was paid for"
    )
    assert reasons[1:] == ["translation_budget_spent"] * 3


async def test_a_store_that_will_not_take_the_file_back_does_not_leave_the_order_to_be_paid_again(
    session, monkeypatch
):
    from app.core.redis import redis_client
    from app.services import attachments
    from app.services.storage.base import StorageUnavailableError

    attachment, row, _ = await _setup(session)
    await object_store().put(attachment.storage_key, docx_bytes("привіт"), DOCX)
    await redis_client.delete(attachments.PENDING_ERASURES)
    real = worker._record
    calls = {"n": 0}

    async def refuse_once(translation_id, status, spent, **artefact):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("the database went away")
        await real(translation_id, status, spent, **artefact)

    async def store_refuses(keys):
        raise StorageUnavailableError("not now")

    monkeypatch.setattr(worker, "_record", refuse_once)
    monkeypatch.setattr(object_store(), "delete", store_refuses)

    await worker.translate_document(row.id, _Upper())

    assert (await _stored(session, row.id)).status == "failed"
    assert await redis_client.smembers(attachments.PENDING_ERASURES) == {f"doc/{row.id}.docx"}
    await redis_client.delete(attachments.PENDING_ERASURES)
