import uuid
from contextlib import contextmanager

import pytest
from starlette.testclient import TestClient

from app.api import deps
from app.api.deps import rate_limit_ws_send
from app.main import app
from conftest import signup_sync

THUMB = "👍"
HEART = "❤️"

_OVERRIDDEN = (rate_limit_ws_send,)


def _noop():
    return None


@pytest.fixture(scope="module")
def client():
    for dep in _OVERRIDDEN:
        app.dependency_overrides[dep] = _noop
    with TestClient(app) as test_client:
        yield test_client
    for dep in _OVERRIDDEN:
        app.dependency_overrides.pop(dep, None)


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
    a_tok, _ = signup_sync(client)
    b_tok, b_id = signup_sync(client)
    a_auth = {"Authorization": f"Bearer {a_tok}"}
    chat_id = client.post("/api/chats", json={"user_id": b_id}, headers=a_auth).json()["id"]
    with _ws(client, a_tok) as wsa:
        wsa.send_json(
            {
                "type": "message.send",
                "payload": {"chat_id": chat_id, "text": "Договір підписано", "client_msg_id": "c1"},
            }
        )
        message_id = _read_until(wsa, "message.ack")["payload"]["message_id"]
    return dict(a_tok=a_tok, b_tok=b_tok, a_auth=a_auth, chat_id=chat_id, message_id=message_id)


def _messages(client, auth, chat_id):
    return client.get(f"/api/chats/{chat_id}/messages", headers=auth).json()["messages"]


def test_a_reaction_reaches_the_other_person_live(client, pair):
    with _ws(client, pair["a_tok"]) as wsa, _ws(client, pair["b_tok"]) as wsb:
        wsb.send_json(
            {
                "type": "reaction.set",
                "payload": {"message_id": pair["message_id"], "emoji": THUMB},
            }
        )
        frame = _read_until(wsa, "reaction.update")

    assert frame["payload"]["message_id"] == pair["message_id"]
    assert [group["emoji"] for group in frame["payload"]["reactions"]] == [THUMB]
    assert len(frame["payload"]["reactions"][0]["user_ids"]) == 1


def test_the_person_who_reacted_hears_back_too(client, pair):
    with _ws(client, pair["b_tok"]) as wsb:
        wsb.send_json(
            {
                "type": "reaction.set",
                "payload": {"message_id": pair["message_id"], "emoji": THUMB},
            }
        )
        frame = _read_until(wsb, "reaction.update")

    assert [group["emoji"] for group in frame["payload"]["reactions"]] == [THUMB]


def test_history_carries_the_reactions(client, pair):
    with _ws(client, pair["b_tok"]) as wsb:
        wsb.send_json(
            {
                "type": "reaction.set",
                "payload": {"message_id": pair["message_id"], "emoji": HEART},
            }
        )
        _read_until(wsb, "reaction.update")

    messages = _messages(client, pair["a_auth"], pair["chat_id"])

    assert [group["emoji"] for group in messages[0]["reactions"]] == [HEART]


def test_a_message_with_no_reactions_carries_an_empty_list(client, pair):
    messages = _messages(client, pair["a_auth"], pair["chat_id"])

    assert messages[0]["reactions"] == []


def test_an_emoji_outside_the_set_is_refused(client, pair):
    with _ws(client, pair["b_tok"]) as wsb:
        wsb.send_json(
            {
                "type": "reaction.set",
                "payload": {"message_id": pair["message_id"], "emoji": "<img src=x>"},
            }
        )
        frame = _read_until(wsb, "error")

    assert frame["payload"]["message"] == "invalid payload"


def test_hammering_reactions_is_cut_off(client, pair, monkeypatch):
    monkeypatch.setattr(deps, "WS_REACTION_MAX", 2)

    with _ws(client, pair["b_tok"]) as wsb:
        for _ in range(12):
            wsb.send_json(
                {
                    "type": "reaction.set",
                    "payload": {"message_id": pair["message_id"], "emoji": THUMB},
                }
            )
        frame = _read_until(wsb, "error", max_frames=8)

    assert frame["payload"]["message"] == "reacting too fast"


def test_reacting_to_someone_elses_chat_is_refused(client, pair):
    suffix = uuid.uuid4().hex[:8]
    outsider_tok, _ = signup_sync(client)

    with _ws(client, outsider_tok) as ws:
        ws.send_json(
            {
                "type": "reaction.set",
                "payload": {"message_id": pair["message_id"], "emoji": THUMB},
            }
        )
        frame = _read_until(ws, "error")

    assert frame["payload"]["message"] == "message not found"
