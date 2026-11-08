import asyncio
import uuid
from types import SimpleNamespace
from urllib.parse import quote

import pytest
from sqlalchemy import select

from app.core.config import settings
from app.core.errors import FileTooLargeError, UnsupportedFileError
from app.services.storage.base import StorageUnavailableError
from app.models import Attachment
from app.services import attachments as attachments_service
from app.services import media
from app.services.storage.factory import object_store

from conftest import signup, tiny_jpeg

JPEG = tiny_jpeg()


def _store():
    return object_store()


async def _upload(client, headers, body=JPEG, content_type="image/jpeg", file_name="photo.jpg"):
    sending = {**headers, "content-type": content_type}
    if file_name is not None:
        sending["x-file-name"] = quote(file_name)
    return await client.post("/api/attachments", content=body, headers=sending)


async def test_a_file_goes_in_and_comes_back_as_an_id(client, session):
    _, headers = await signup(client)

    response = await _upload(client, headers)

    assert response.status_code == 201
    body = response.json()
    assert body["kind"] == "image"
    assert body["file_name"] == "photo.jpg"
    assert body["content_type"] == "image/jpeg"
    assert body["size_bytes"] > 0
    uuid.UUID(body["id"])


async def test_the_bytes_reach_the_store(client, session):
    _, headers = await signup(client)

    response = await _upload(client, headers)

    stored = await session.scalar(
        select(Attachment).where(Attachment.id == uuid.UUID(response.json()["id"]))
    )
    kept, content_type = _store().objects[stored.storage_key]
    assert content_type == "image/jpeg"
    assert kept.startswith(b"\xff\xd8\xff")


async def test_a_fresh_upload_belongs_to_no_message(client, session):
    _, headers = await signup(client)

    response = await _upload(client, headers)

    stored = await session.scalar(
        select(Attachment).where(Attachment.id == uuid.UUID(response.json()["id"]))
    )
    assert stored.message_id is None


async def test_the_response_never_says_where_the_bytes_live(client):
    _, headers = await signup(client)

    response = await _upload(client, headers)

    assert "storage_key" not in response.json()


async def test_signing_in_is_required(client):
    response = await _upload(client, {})

    assert response.status_code == 401


async def test_an_unaccepted_type_is_refused(client):
    _, headers = await signup(client)

    response = await _upload(client, headers, content_type="application/x-msdownload")

    assert response.status_code == 415


async def test_a_refused_type_is_refused_before_the_body_is_read(client):
    _, headers = await signup(client)
    seen = []

    async def watched():
        seen.append(1)
        yield b"x"

    with pytest.raises(UnsupportedFileError):
        await attachments_service.store_upload(
            None,
            _store(),
            object(),
            content_type="application/x-msdownload",
            file_name="virus.exe",
            chunks=watched(),
        )

    assert seen == []


async def test_a_file_over_the_limit_is_refused(client, monkeypatch):
    _, headers = await signup(client)
    monkeypatch.setattr(settings, "attachment_max_bytes", 32)

    response = await _upload(client, headers, body=b"x" * 64)

    assert response.status_code == 413


async def test_an_honest_content_length_is_refused_before_reading(monkeypatch):
    monkeypatch.setattr(settings, "attachment_max_bytes", 32)
    read = []

    async def watched():
        read.append(1)
        yield b"x" * 64

    with pytest.raises(FileTooLargeError):
        await attachments_service.read_within_limit(watched(), 32, announced=64)

    assert read == []


async def test_a_lying_content_length_is_still_caught(monkeypatch):
    read = 0

    async def lying():
        nonlocal read
        for _ in range(10):
            read += 1
            yield b"x" * 16

    with pytest.raises(FileTooLargeError):
        await attachments_service.read_within_limit(lying(), 32, announced=10)

    assert read < 10


async def test_an_empty_body_is_refused(client):
    _, headers = await signup(client)

    response = await _upload(client, headers, body=b"")

    assert response.status_code == 415


async def test_a_file_name_survives_being_ukrainian(client):
    _, headers = await signup(client)

    response = await _upload(client, headers, file_name="Звіт за квартал.jpg")

    assert response.json()["file_name"] == "Звіт за квартал.jpg"


@pytest.mark.parametrize(
    "sent,kept",
    [
        ("../../etc/passwd", "passwd"),
        ("C:\\Users\\me\\secret.jpg", "secret.jpg"),
        ("photo\n\r.jpg", "photo.jpg"),
        ("", "file"),
        ("x" * 400, "x" * 255),
        ("..", "file"),
        (".", "file"),
        ("...", "file"),
        ("..jpg", "..jpg"),
    ],
)
def test_a_file_name_is_a_name_and_nothing_else(sent, kept):
    assert attachments_service.safe_file_name(quote(sent)) == kept


class _RefusingSession:

    def add(self, _instance) -> None:
        pass

    async def commit(self) -> None:
        raise RuntimeError("the database said no")


class _SulkingStore:
    def __init__(self) -> None:
        self.asked_to_delete: list[str] = []

    async def put(self, key, data, content_type) -> None:
        pass

    def signed_url(self, key, expires_seconds, disposition=None) -> str:
        return ""

    async def delete(self, keys) -> None:
        self.asked_to_delete.extend(keys)
        raise StorageUnavailableError("not now")


async def test_a_failed_commit_reports_the_database_and_not_the_cleanup(caplog):
    store = _SulkingStore()

    async def chunks():
        yield JPEG

    with pytest.raises(RuntimeError, match="the database said no"):
        await attachments_service.store_upload(
            _RefusingSession(),
            store,
            SimpleNamespace(id=uuid.uuid4()),
            content_type="image/jpeg",
            file_name="photo.jpg",
            chunks=chunks(),
        )

    assert store.asked_to_delete, "the object it had already written was never cleaned up"
    assert "could not erase 1 stored object" in caplog.text


async def test_a_refused_upload_still_frees_its_slot():
    before = attachments_service._in_flight
    store = _SulkingStore()

    async def chunks():
        yield JPEG

    with pytest.raises(RuntimeError):
        await attachments_service.store_upload(
            _RefusingSession(),
            store,
            SimpleNamespace(id=uuid.uuid4()),
            content_type="image/jpeg",
            file_name="photo.jpg",
            chunks=chunks(),
        )

    assert attachments_service._in_flight == before


def test_the_key_carries_no_file_name():
    key = attachments_service.storage_key(uuid.uuid4(), ".xlsx")

    assert key.endswith(".xlsx")
    assert "layoffs" not in key
    assert key.count("/") == 2


def test_two_uploads_never_share_a_key():
    owner = uuid.uuid4()

    assert attachments_service.storage_key(owner, ".jpg") != attachments_service.storage_key(
        owner, ".jpg"
    )


@pytest.mark.parametrize(
    "sent,stored",
    [("IMAGE/JPEG", "image/jpeg"), ("image/jpeg; charset=binary", "image/jpeg")],
)
async def test_a_type_is_stored_the_way_we_spell_it(client, session, sent, stored):
    _, headers = await signup(client)

    response = await _upload(client, headers, content_type=sent)

    assert response.json()["content_type"] == stored


@pytest.mark.parametrize(
    "sent,name,stored",
    [
        ("text/plain", "звіт.csv", "text/csv"),
        ("text/csv", "нотатки.txt", "text/plain"),
        ("text/plain", "нотатки", "text/plain"),
        ("text/csv", "звіт.csv", "text/csv"),
    ],
)
async def test_a_table_sent_as_prose_is_still_stored_as_a_table(
    client, session, sent, name, stored
):
    _, headers = await signup(client)
    body = "Прізвище,Сума\nШевченко,1200\n".encode()

    response = await _upload(client, headers, body, sent, name)

    assert response.json()["content_type"] == stored


def test_the_name_only_ever_chooses_between_the_two_text_types():
    assert attachments_service.settled_text_type("image/jpeg", "photo.csv") == "image/jpeg"
    assert attachments_service.settled_text_type("application/pdf", "x.txt") == "application/pdf"


async def test_a_failed_store_leaves_no_row_behind(client, session, monkeypatch):
    _, headers = await signup(client)

    async def refuse(*_args, **_kwargs):
        raise RuntimeError("the store is down")

    monkeypatch.setattr(_store(), "put", refuse)
    before = len(list(await session.scalars(select(Attachment.id))))

    with pytest.raises(RuntimeError):
        await _upload(client, headers)

    assert len(list(await session.scalars(select(Attachment.id)))) == before


async def test_a_failed_commit_takes_the_object_back_out(client, session, monkeypatch):
    _, headers = await signup(client)
    kept_before = set(_store().objects)

    async def refuse_to_commit():
        raise RuntimeError("the database went away")

    monkeypatch.setattr(session, "commit", refuse_to_commit)

    with pytest.raises(RuntimeError):
        await _upload(client, headers)

    assert set(_store().objects) == kept_before


async def _wait_until_in_flight(count: int) -> None:
    for _ in range(1000):
        if attachments_service._in_flight >= count:
            return
        await asyncio.sleep(0)
    raise AssertionError(f"no upload reached the guard: in flight {attachments_service._in_flight}")


async def test_a_burst_is_refused_rather_than_taking_the_instance_down(client, monkeypatch):
    monkeypatch.setattr(attachments_service, "MAX_CONCURRENT_UPLOADS", 1)
    holding = asyncio.Event()
    real = media.strip_metadata

    async def wait_first(data, content_type):
        await holding.wait()
        return await real(data, content_type)

    monkeypatch.setattr(media, "strip_metadata", wait_first)
    _, headers = await signup(client)

    occupying = asyncio.create_task(_upload(client, headers))
    await _wait_until_in_flight(1)
    try:
        refused = await asyncio.wait_for(_upload(client, headers), timeout=5)
    finally:
        holding.set()
        await occupying

    assert refused.status_code == 503
    assert occupying.result().status_code == 201


async def test_a_refused_file_does_not_keep_its_place(client, monkeypatch):
    monkeypatch.setattr(attachments_service, "MAX_CONCURRENT_UPLOADS", 2)
    _, headers = await signup(client)

    for _ in range(5):
        refused = await _upload(client, headers, body=b"MZ\x90\x00", content_type="application/pdf")
        assert refused.status_code == 415

    assert (await _upload(client, headers)).status_code == 201


def test_the_ceiling_leaves_room_for_the_process_itself():
    assert attachments_service.MAX_CONCURRENT_UPLOADS <= 4
