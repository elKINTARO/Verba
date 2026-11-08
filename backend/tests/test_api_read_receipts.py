import uuid
from contextlib import contextmanager

import pytest
from starlette.testclient import TestClient

from app.api.deps import rate_limit_ws_send
from app.main import app
from conftest import signup_sync

_OVERRIDDEN = (rate_limit_ws_send,)


def _noop():
    return None


@pytest.fixture(scope="module")
def client():
    from app.core.config import settings

    was = settings.role
    settings.role = "api"
    for dep in _OVERRIDDEN:
        app.dependency_overrides[dep] = _noop
    with TestClient(app) as test_client:
        yield test_client
    for dep in _OVERRIDDEN:
        app.dependency_overrides.pop(dep, None)
    settings.role = was


@contextmanager
def _ws(client, token):
    with client.websocket_connect("/api/ws") as ws:
        ws.send_json({"type": "auth", "payload": {"token": token}})
        yield ws


def _read_until(ws, wanted_type, max_frames=8):
    seen = []
    for _ in range(max_frames):
        frame = ws.receive_json()
        seen.append(frame["type"])
        if frame["type"] == wanted_type:
            return frame
    raise AssertionError(f"{wanted_type} not received; got {seen}")


@pytest.fixture
def pair(client):
    suffix = uuid.uuid4().hex[:8]
    a_tok, a_id = signup_sync(client)
    b_tok, b_id = signup_sync(client)
    a_auth = {"Authorization": f"Bearer {a_tok}"}
    b_auth = {"Authorization": f"Bearer {b_tok}"}
    chat_id = client.post("/api/chats", json={"user_id": b_id}, headers=a_auth).json()["id"]
    with _ws(client, a_tok) as wsa:
        wsa.send_json(
            {
                "type": "message.send",
                "payload": {"chat_id": chat_id, "text": "Готово?", "client_msg_id": "c1"},
            }
        )
        _read_until(wsa, "message.ack")
    return dict(
        a_tok=a_tok, b_tok=b_tok, a_auth=a_auth, b_auth=b_auth,
        a_id=a_id, b_id=b_id, chat_id=chat_id,
    )


def _capture_fanout(monkeypatch) -> list[tuple[set, dict]]:
    from app.services.presence import hub

    seen: list[tuple[set, dict]] = []

    async def _capture(user_ids, frame):
        if frame.get("type") == "chat.read":
            seen.append((set(user_ids), frame))

    monkeypatch.setattr(hub, "send_to_users", _capture)
    return seen


def _chat(client, auth, chat_id):
    chats = client.get("/api/chats", headers=auth).json()
    return next(c for c in chats if c["id"] == chat_id)


def test_the_sender_sees_nothing_read_before_the_other_side_opens_it(client, pair):
    assert _chat(client, pair["a_auth"], pair["chat_id"])["others_read_at"] is None


def test_the_sender_sees_it_once_the_other_side_opens_it(client, pair):
    client.post(f"/api/chats/{pair['chat_id']}/read", headers=pair["b_auth"])

    assert _chat(client, pair["a_auth"], pair["chat_id"])["others_read_at"] is not None


def test_the_sender_is_told_live(client, pair, monkeypatch):
    frames = _capture_fanout(monkeypatch)

    client.post(f"/api/chats/{pair['chat_id']}/read", headers=pair["b_auth"])

    (recipients, frame), = frames
    assert frame["payload"]["chat_id"] == pair["chat_id"]
    assert frame["payload"]["user_id"] == pair["b_id"]
    assert frame["payload"]["read_at"] is not None


def test_opening_your_own_chat_does_not_tell_you_that_you_read_it(client, pair, monkeypatch):
    frames = _capture_fanout(monkeypatch)

    client.post(f"/api/chats/{pair['chat_id']}/read", headers=pair["b_auth"])

    (recipients, _), = frames
    assert recipients == {uuid.UUID(pair["a_id"])}


def test_marking_read_without_a_token_is_refused(client, pair):
    assert client.post(f"/api/chats/{pair['chat_id']}/read").status_code == 401


def test_a_stranger_cannot_mark_the_chat_read(client, pair):
    suffix = uuid.uuid4().hex[:8]
    tok, _ = signup_sync(client)

    response = client.post(
        f"/api/chats/{pair['chat_id']}/read", headers={"Authorization": f"Bearer {tok}"}
    )

    assert response.status_code == 404


def test_the_read_state_survives_a_reload(client, pair):
    client.post(f"/api/chats/{pair['chat_id']}/read", headers=pair["b_auth"])

    first = _chat(client, pair["a_auth"], pair["chat_id"])["others_read_at"]
    second = _chat(client, pair["a_auth"], pair["chat_id"])["others_read_at"]

    assert first == second is not None
