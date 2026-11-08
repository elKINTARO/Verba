import asyncio
import uuid
import zipfile
from contextlib import contextmanager
from io import BytesIO
from urllib.parse import quote

import pytest
import redis.asyncio as aioredis
from sqlalchemy import NullPool, func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from starlette.testclient import TestClient

from app.api.deps import rate_limit_ws_send
from app.core.config import settings
from app.main import app
from app.models import Attachment, DocumentTranslation
from app.services import queue
from app.api.ws import routes as ws_routes
from app.services.documents import worker

from conftest import signup_sync

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

FIVE_LANGUAGES = ("uk", "en", "fr", "de", "pl")


def _noop():
    return None


@pytest.fixture(scope="module")
def client():
    app.dependency_overrides[rate_limit_ws_send] = _noop
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.pop(rate_limit_ws_send, None)


@contextmanager
def _ws(client, token):
    with client.websocket_connect("/api/ws") as ws:
        ws.send_json({"type": "auth", "payload": {"token": token}})
        yield ws


def _read_until(ws, wanted_type, max_frames=10):
    for _ in range(max_frames):
        frame = ws.receive_json()
        if frame["type"] == wanted_type:
            return frame
    raise AssertionError(f"{wanted_type} never arrived")


def _docx_bytes() -> bytes:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr(
            "word/document.xml",
            f'<w:document xmlns:w="{W}"><w:body><w:p><w:r><w:t>Сторони домовились</w:t>'
            "</w:r></w:p></w:body></w:document>",
        )
    return buffer.getvalue()


def _asking_redis(work):

    async def run():
        own = aioredis.from_url(settings.redis_url, decode_responses=True)
        try:
            return await work(own)
        finally:
            await own.aclose()

    return asyncio.run(run())


def _asking_the_database(work):
    async def run():
        engine = create_async_engine(settings.database_url, poolclass=NullPool)
        maker = async_sessionmaker(engine, expire_on_commit=False)
        try:
            async with maker() as session:
                return await work(session)
        finally:
            await engine.dispose()

    return asyncio.run(run())


def _empty_the_queues():
    async def clean(redis):
        await redis.delete(
            queue.DOCUMENT_QUEUE,
            queue.DOCUMENT_PROCESSING,
            queue.TRANSLATION_QUEUE,
            queue.TRANSLATION_PROCESSING,
        )

    _asking_redis(clean)


@pytest.fixture(autouse=True)
def quiet_queues():
    _empty_the_queues()
    yield
    _empty_the_queues()


def _queued():
    async def read(redis):
        return (
            await redis.lrange(queue.DOCUMENT_QUEUE, 0, -1),
            await redis.lrange(queue.TRANSLATION_QUEUE, 0, -1),
        )

    return _asking_redis(read)


def _rows_for(attachment_id: str) -> int:
    async def count(session):
        return await session.scalar(
            select(func.count())
            .select_from(DocumentTranslation)
            .where(DocumentTranslation.attachment_id == uuid.UUID(attachment_id))
        )

    return _asking_the_database(count)


def _stored_type(attachment_id: str) -> str:
    async def read(session):
        return await session.scalar(
            select(Attachment.content_type).where(Attachment.id == uuid.UUID(attachment_id))
        )

    return _asking_the_database(read)


def _a_group_of_five_languages(client):
    sender, _ = signup_sync(client, "Sender")
    others = []
    for language in FIVE_LANGUAGES[1:]:
        token, user_id = signup_sync(client, f"Reads {language}")
        client.patch(
            "/api/users/me",
            json={"reading_language": language},
            headers={"Authorization": f"Bearer {token}"},
        )
        others.append(user_id)
    client.patch(
        "/api/users/me",
        json={"reading_language": FIVE_LANGUAGES[0]},
        headers={"Authorization": f"Bearer {sender}"},
    )
    chat_id = client.post(
        "/api/chats/group",
        json={"user_ids": others, "title": "Contracts"},
        headers={"Authorization": f"Bearer {sender}"},
    ).json()["id"]
    return sender, chat_id


def _send_a_document(client, token, chat_id, caption="ось договір") -> str:
    uploaded = client.post(
        "/api/attachments",
        content=_docx_bytes(),
        headers={
            "Authorization": f"Bearer {token}",
            "content-type": DOCX,
            "x-file-name": quote("Договір.docx"),
        },
    )
    assert uploaded.status_code == 201, uploaded.text
    attachment_id = uploaded.json()["id"]

    with _ws(client, token) as ws:
        _read_until(ws, "presence.snapshot")
        ws.send_json(
            {
                "type": "message.send",
                "payload": {
                    "chat_id": chat_id,
                    "text": caption,
                    "attachment_id": attachment_id,
                    "client_msg_id": "contract",
                },
            }
        )
        ws.send_json(
            {
                "type": "message.send",
                "payload": {"chat_id": chat_id, "text": "по", "client_msg_id": "fence"},
            }
        )
        for _ in range(20):
            frame = ws.receive_json()
            if frame["type"] == "message.ack" and frame["payload"]["client_msg_id"] == "fence":
                break
        else:
            raise AssertionError("the fence never came back")
    return attachment_id


class _Watches:

    def __init__(self, monkeypatch):
        self.ordered: list = []
        self.translated: list = []

        async def note_order(work_id):
            self.ordered.append(work_id)

        async def note_translation(*args, **kwargs):
            self.translated.append(args)
            raise AssertionError("a document was translated without anybody asking")

        monkeypatch.setattr(queue.DOCUMENTS, "enqueue", note_order)
        monkeypatch.setattr(worker, "translate_units", note_translation)


def test_a_document_sent_to_five_languages_translates_itself_into_none_of_them(
    client, monkeypatch
):
    watch = _Watches(monkeypatch)
    captions: list = []

    async def note_caption(message_id):
        captions.append(message_id)

    monkeypatch.setattr(ws_routes, "enqueue_translation", note_caption)

    sender, chat_id = _a_group_of_five_languages(client)
    attachment_id = _send_a_document(client, sender, chat_id)

    assert _stored_type(attachment_id) == DOCX, "a file that cannot be translated proves nothing"
    assert captions, "the caption was not queued either — this path is not alive"
    assert watch.ordered == []
    assert watch.translated == []
    assert _rows_for(attachment_id) == 0


def test_reading_the_chat_does_not_order_anything_either(client, monkeypatch):
    watch = _Watches(monkeypatch)
    sender, chat_id = _a_group_of_five_languages(client)
    attachment_id = _send_a_document(client, sender, chat_id)
    auth = {"Authorization": f"Bearer {sender}"}

    history = client.get(f"/api/chats/{chat_id}/messages", headers=auth)
    listed = client.get("/api/chats", headers=auth)

    carrying = [m for m in history.json()["messages"] if m["attachment"]]
    assert len(carrying) == 1
    assert carrying[0]["attachment"]["translation"] is None
    assert watch.ordered == []
    assert _rows_for(attachment_id) == 0


def test_the_button_is_what_orders_it(client, monkeypatch):
    watch = _Watches(monkeypatch)
    sender, chat_id = _a_group_of_five_languages(client)
    attachment_id = _send_a_document(client, sender, chat_id)

    asked = client.post(
        f"/api/attachments/{attachment_id}/translate",
        headers={"Authorization": f"Bearer {sender}"},
    )

    assert asked.status_code == 202
    assert len(watch.ordered) == 1
    assert _rows_for(attachment_id) == 1
