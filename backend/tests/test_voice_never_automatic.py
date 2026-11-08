import pytest
from starlette.testclient import TestClient

from app.api.deps import rate_limit_ws_send
from app.core.config import settings
from app.main import app
from app.services import queue
from app.services.transcription.providers.mock import MockTranscriber
from conftest import signup_sync
from test_ws_integration import (
    _read_until,
    _send_and_drain,
    _upload_a_recording,
    _ws,
)

LANGUAGES = ["en", "fr", "de", "pl", "es"]


@pytest.fixture(scope="module")
def client():
    app.dependency_overrides[rate_limit_ws_send] = lambda: None
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.pop(rate_limit_ws_send, None)


def test_a_voice_message_to_a_group_of_five_languages_costs_nothing_until_somebody_presses(
    client, monkeypatch
):
    monkeypatch.setattr(settings, "stt_provider", "mock")
    enqueued: list[tuple[str, str]] = []

    async def spy(self, work_id):
        enqueued.append((self.name, str(work_id)))

    async def forbidden(self, request):
        raise AssertionError("speech was recognised without anybody asking")

    monkeypatch.setattr(queue._Queue, "enqueue", spy)
    monkeypatch.setattr(MockTranscriber, "transcribe", forbidden)

    sender, _ = signup_sync(client)
    readers = [signup_sync(client) for _ in LANGUAGES]
    for (token, _), language in zip(readers, LANGUAGES, strict=True):
        client.patch(
            "/api/users/me",
            json={"reading_language": language},
            headers={"Authorization": f"Bearer {token}"},
        )
    chat_id = client.post(
        "/api/chats/group",
        json={"user_ids": [user_id for _, user_id in readers], "title": "voices"},
        headers={"Authorization": f"Bearer {sender}"},
    ).json()["id"]
    attachment_id = _upload_a_recording(client, sender)

    with _ws(client, sender) as ws:
        _read_until(ws, "presence.snapshot")
        seen = _send_and_drain(
            ws,
            [
                {
                    "type": "message.send",
                    "payload": {
                        "chat_id": chat_id,
                        "attachment_id": attachment_id,
                        "client_msg_id": "voice",
                    },
                },
                {
                    "type": "message.send",
                    "payload": {"chat_id": chat_id, "text": "після", "client_msg_id": "fence"},
                },
                {
                    "type": "message.send",
                    "payload": {"chat_id": chat_id, "text": "ще", "client_msg_id": "fence2"},
                },
            ],
            stop_at="fence2",
        )

    voice_id = next(
        f["payload"]["message_id"]
        for f in seen
        if f["type"] == "message.ack" and f["payload"]["client_msg_id"] == "voice"
    )

    assert enqueued, "the fence message should have reached the queue, so the test saw the end"
    assert all(work_id != voice_id for _, work_id in enqueued), f"queued by itself: {enqueued}"
    assert {name for name, _ in enqueued} == {"translations"}
    for token, _ in readers:
        page = client.get(
            f"/api/chats/{chat_id}/messages", headers={"Authorization": f"Bearer {token}"}
        ).json()["messages"]
        voice = next(m for m in page if m["id"] == voice_id)
        assert voice["attachment"]["transcript"] is None
        assert voice["translation_pending"] is False
        assert voice["translated_text"] is None
