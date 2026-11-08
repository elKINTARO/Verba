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
    a_tok, _ = signup_sync(client)
    b_tok, b_id = signup_sync(client)
    a_auth = {"Authorization": f"Bearer {a_tok}"}
    b_auth = {"Authorization": f"Bearer {b_tok}"}
    chat_id = client.post("/api/chats", json={"user_id": b_id}, headers=a_auth).json()["id"]
    with _ws(client, a_tok) as wsa:
        wsa.send_json(
            {
                "type": "message.send",
                "payload": {"chat_id": chat_id, "text": "дедлан у птяницю", "client_msg_id": "c1"},
            }
        )
        message_id = _read_until(wsa, "message.ack")["payload"]["message_id"]
    return dict(
        a_tok=a_tok, b_tok=b_tok, a_auth=a_auth, b_auth=b_auth,
        chat_id=chat_id, message_id=message_id,
    )


def _patch(client, auth, chat_id, message_id, text):
    return client.patch(
        f"/api/chats/{chat_id}/messages/{message_id}", json={"text": text}, headers=auth
    )


def test_the_author_edits_and_gets_the_new_message_back(client, pair):
    response = _patch(
        client, pair["a_auth"], pair["chat_id"], pair["message_id"], "дедлайн у п'ятницю"
    )

    assert response.status_code == 200
    body = response.json()
    assert body["original_text"] == "дедлайн у п'ятницю"
    assert body["edited_at"] is not None


def test_the_caller_is_not_handed_back_the_translation_of_what_they_replaced(client, pair):
    """It was just deleted. Echoing it would undo the edit on the author's screen."""
    body = _patch(
        client, pair["a_auth"], pair["chat_id"], pair["message_id"], "інший текст"
    ).json()

    assert body["translated_text"] is None
    assert body["translation_pending"] is True
    assert body["reactions"] == []


def test_the_other_side_is_told_live(client, pair):
    with _ws(client, pair["b_tok"]) as wsb:
        _patch(client, pair["a_auth"], pair["chat_id"], pair["message_id"], "виправлено")
        frame = _read_until(wsb, "message.edited")

    assert frame["payload"]["message_id"] == pair["message_id"]
    assert frame["payload"]["text"] == "виправлено"
    assert frame["payload"]["edited_at"] is not None


def test_the_reader_cannot_edit_the_senders_message(client, pair):
    response = _patch(
        client, pair["b_auth"], pair["chat_id"], pair["message_id"], "я цього не писав"
    )

    assert response.status_code == 403


def test_a_stranger_gets_nothing_at_all(client, pair):
    suffix = uuid.uuid4().hex[:8]
    tok, _ = signup_sync(client)

    response = _patch(
        client, {"Authorization": f"Bearer {tok}"},
        pair["chat_id"], pair["message_id"], "чуже",
    )

    assert response.status_code == 404


def test_editing_without_a_token_is_refused(client, pair):
    response = client.patch(
        f"/api/chats/{pair['chat_id']}/messages/{pair['message_id']}",
        json={"text": "анонімно"},
    )

    assert response.status_code == 401


def test_a_body_too_long_to_send_cannot_be_edited_in(client, pair):
    response = _patch(client, pair["a_auth"], pair["chat_id"], pair["message_id"], "x" * 4001)

    assert response.status_code == 422


@pytest.mark.parametrize("text", ["", "   ", "​"])
def test_a_text_message_cannot_be_emptied_by_editing(client, pair, text):
    response = _patch(client, pair["a_auth"], pair["chat_id"], pair["message_id"], text)

    assert response.status_code == 400


def test_the_edit_shows_up_in_history_for_the_other_person(client, pair):
    _patch(client, pair["a_auth"], pair["chat_id"], pair["message_id"], "остаточний текст")

    messages = client.get(
        f"/api/chats/{pair['chat_id']}/messages", headers=pair["b_auth"]
    ).json()["messages"]
    edited = next(m for m in messages if m["id"] == pair["message_id"])

    assert edited["original_text"] == "остаточний текст"
    assert edited["edited_at"] is not None


def test_an_untouched_message_never_claims_to_have_been_edited(client, pair):
    messages = client.get(
        f"/api/chats/{pair['chat_id']}/messages", headers=pair["a_auth"]
    ).json()["messages"]

    assert all(m["edited_at"] is None for m in messages)


def test_editing_is_rate_limited_so_it_cannot_drain_the_translation_budget(client):
    from app.api.deps import EDIT_MAX

    suffix = uuid.uuid4().hex[:8]
    a_tok, _ = signup_sync(client)
    b_tok, b_id = signup_sync(client)
    auth = {"Authorization": f"Bearer {a_tok}"}
    chat_id = client.post("/api/chats", json={"user_id": b_id}, headers=auth).json()["id"]
    with _ws(client, a_tok) as ws:
        ws.send_json(
            {
                "type": "message.send",
                "payload": {"chat_id": chat_id, "text": "перше", "client_msg_id": "rl"},
            }
        )
        message_id = _read_until(ws, "message.ack")["payload"]["message_id"]

    codes = [
        _patch(client, auth, chat_id, message_id, f"версія {i}").status_code
        for i in range(EDIT_MAX + 2)
    ]

    assert 429 in codes, codes


def _send_voice(client, pair) -> str:
    from conftest import tiny_m4a

    uploaded = client.post(
        "/api/attachments",
        content=tiny_m4a(),
        headers={
            **pair["a_auth"],
            "content-type": "audio/mp4",
            "x-file-name": "voice.m4a",
            "x-audio-duration-ms": "23400",
        },
    )
    assert uploaded.status_code == 201, uploaded.text
    with _ws(client, pair["a_tok"]) as ws:
        ws.send_json(
            {
                "type": "message.send",
                "payload": {
                    "chat_id": pair["chat_id"],
                    "attachment_id": uploaded.json()["id"],
                    "client_msg_id": "voice",
                },
            }
        )
        return _read_until(ws, "message.ack")["payload"]["message_id"]


def test_a_voice_message_cannot_be_edited_and_stays_as_it_was(client, pair):
    voice_id = _send_voice(client, pair)

    response = _patch(client, pair["a_auth"], pair["chat_id"], voice_id, "підпис")

    assert response.status_code == 409
    rows = client.get(
        f"/api/chats/{pair['chat_id']}/messages", headers=pair["a_auth"]
    ).json()["messages"]
    voice = next(r for r in rows if r["id"] == voice_id)
    assert voice["original_text"] == ""
    assert voice["edited_at"] is None


def test_clearing_the_text_of_a_voice_message_is_refused_the_same_way(client, pair):
    voice_id = _send_voice(client, pair)

    response = _patch(client, pair["a_auth"], pair["chat_id"], voice_id, "")

    assert response.status_code == 409


def test_the_reader_of_a_voice_message_is_still_told_it_is_not_theirs(client, pair):
    voice_id = _send_voice(client, pair)

    response = _patch(client, pair["b_auth"], pair["chat_id"], voice_id, "підпис")

    assert response.status_code == 403


def test_nobody_is_told_about_an_edit_of_a_voice_message(client, pair):
    voice_id = _send_voice(client, pair)

    with _ws(client, pair["b_tok"]) as wsb:
        _patch(client, pair["a_auth"], pair["chat_id"], voice_id, "підпис")
        _patch(client, pair["a_auth"], pair["chat_id"], pair["message_id"], "після голосового")
        frame = _read_until(wsb, "message.edited")

    assert frame["payload"]["message_id"] == pair["message_id"]
