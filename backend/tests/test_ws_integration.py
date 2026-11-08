import asyncio
import uuid
from contextlib import contextmanager

import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.api.deps import rate_limit_ws_send
from app.core.config import settings
from app.api.ws import routes as ws_routes
from app.main import app
from conftest import signup_sync

_OVERRIDDEN = (rate_limit_ws_send,)


def _noop():
    return None


@contextmanager
def _ws(client, token):
    with client.websocket_connect("/api/ws") as ws:
        ws.send_json({"type": "auth", "payload": {"token": token}})
        yield ws


@pytest.fixture(scope="module")
def client():
    for dep in _OVERRIDDEN:
        app.dependency_overrides[dep] = _noop
    with TestClient(app) as test_client:
        yield test_client
    for dep in _OVERRIDDEN:
        app.dependency_overrides.pop(dep, None)


def _read_until(ws, wanted_type, max_frames=8):
    frames = []
    for _ in range(max_frames):
        frame = ws.receive_json()
        frames.append(frame)
        if frame["type"] == wanted_type:
            return frames
    raise AssertionError(f"{wanted_type} not received; got {[f['type'] for f in frames]}")


def _ping_and_read(wsa, wsb, chat_id, client_msg_id):
    wsa.send_json(
        {
            "type": "message.send",
            "payload": {"chat_id": chat_id, "text": "ping", "client_msg_id": client_msg_id},
        }
    )
    return _read_until(wsb, "message.new")


def test_rename_notifies_chat_partners(client):
    suffix = uuid.uuid4().hex[:8]
    a_tok, a_id = signup_sync(client)
    b_tok, b_id = signup_sync(client)
    a_auth = {"Authorization": f"Bearer {a_tok}"}
    chat_id = client.post("/api/chats", json={"user_id": b_id}, headers=a_auth).json()["id"]

    with _ws(client, a_tok) as wsa, _ws(client, b_tok) as wsb:
        renamed = client.patch("/api/users/me", json={"display_name": "Renamed"}, headers=a_auth)
        assert renamed.status_code == 200
        updates = [f for f in _ping_and_read(wsa, wsb, chat_id, "c1") if f["type"] == "user.updated"]
        assert updates and updates[0]["payload"]["user_id"] == a_id

        client.patch("/api/users/me", json={"reading_language": "de"}, headers=a_auth)
        frames = _ping_and_read(wsa, wsb, chat_id, "c2")
        assert not any(f["type"] == "user.updated" for f in frames)


def test_a_post_ack_failure_does_not_also_report_an_error(client, monkeypatch):
    from app.api.ws import routes

    real_send = routes.hub.send_to_users

    async def _boom(user_ids, frame, *args, **kwargs):
        # Fail only the message fan-out, not presence broadcasts on the same method.
        if isinstance(frame, dict) and frame.get("type") == "message.new":
            raise RuntimeError("fan-out down after commit")
        return await real_send(user_ids, frame, *args, **kwargs)

    monkeypatch.setattr(routes.hub, "send_to_users", _boom)

    suffix = uuid.uuid4().hex[:8]
    a_tok, _ = signup_sync(client)
    b_tok, b_id = signup_sync(client)
    chat_id = client.post(
        "/api/chats", json={"user_id": b_id}, headers={"Authorization": f"Bearer {a_tok}"}
    ).json()["id"]

    with _ws(client, a_tok) as ws:
        _read_until(ws, "presence.snapshot")
        ws.send_json(
            {
                "type": "message.send",
                "payload": {"chat_id": chat_id, "text": "hi", "client_msg_id": "boom-one"},
            }
        )
        ws.send_json({"type": "message.send", "payload": ["nonsense"]})

        seen = []
        for _ in range(8):
            frame = ws.receive_json()
            seen.append(frame)
            if frame["type"] == "error" and frame["payload"].get("message") == "invalid payload":
                break
        else:
            raise AssertionError(f"marker not received; got {[f['type'] for f in seen]}")

    types = [f["type"] for f in seen]
    assert "message.ack" in types
    assert not any(
        f["type"] == "error" and f["payload"].get("client_msg_id") == "boom-one" for f in seen
    ), "a committed message must not also get an error frame"


def test_rejected_send_names_the_message_it_rejected(client):
    suffix = uuid.uuid4().hex[:8]
    a_tok, _ = signup_sync(client)
    b_tok, b_id = signup_sync(client)
    chat_id = client.post(
        "/api/chats", json={"user_id": b_id}, headers={"Authorization": f"Bearer {a_tok}"}
    ).json()["id"]

    with _ws(client, a_tok) as wsa:
        wsa.send_json(
            {
                "type": "message.send",
                "payload": {"chat_id": chat_id, "text": "x" * 4001, "client_msg_id": "too-long"},
            }
        )
        error = _read_until(wsa, "error")[-1]
        assert error["payload"]["client_msg_id"] == "too-long"

        wsa.send_json({"type": "message.send", "payload": ["nonsense"]})
        assert _read_until(wsa, "error")[-1]["payload"]["message"] == "invalid payload"


def test_an_internal_error_names_the_message_it_lost(client, monkeypatch):
    from app.api.ws import routes

    async def _boom(*args, **kwargs):
        raise RuntimeError("database went away")

    monkeypatch.setattr(routes, "_on_send", _boom)

    suffix = uuid.uuid4().hex[:8]
    a_tok, _ = signup_sync(client)
    b_tok, b_id = signup_sync(client)
    chat_id = client.post(
        "/api/chats", json={"user_id": b_id}, headers={"Authorization": f"Bearer {a_tok}"}
    ).json()["id"]

    with _ws(client, a_tok) as ws:
        _read_until(ws, "presence.snapshot")
        ws.send_json(
            {
                "type": "message.send",
                "payload": {"chat_id": chat_id, "text": "hi", "client_msg_id": "lost-one"},
            }
        )
        error = _read_until(ws, "error")[-1]
        assert error["payload"]["message"] == "internal error"
        assert error["payload"]["client_msg_id"] == "lost-one"


def test_binary_frame_is_rejected_cleanly_not_by_crashing(client):
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/api/ws") as ws:
            ws.send_bytes(b"\x00\x01\x02not-json")
            ws.receive_json()

    suffix = uuid.uuid4().hex[:8]
    tok, _ = signup_sync(client)
    with _ws(client, tok) as ws:
        _read_until(ws, "presence.snapshot")
        ws.send_bytes(b"\x00\x01\x02not-json")
        assert _read_until(ws, "error")[-1]["payload"]["message"] == "expected a text frame"
        ws.send_json({"type": "nonsense", "payload": {}})
        assert _read_until(ws, "error")[-1]["payload"]["message"] == "unknown frame type"


def test_typing_frames_are_rate_limited(client):
    from app.api.deps import WS_TYPING_MAX
    from app.core.redis import redis_client

    suffix = uuid.uuid4().hex[:8]
    a_tok, a_id = signup_sync(client)
    b_tok, b_id = signup_sync(client)
    chat_id = client.post(
        "/api/chats", json={"user_id": b_id}, headers={"Authorization": f"Bearer {a_tok}"}
    ).json()["id"]

    with _ws(client, a_tok) as wsa, _ws(client, b_tok) as wsb:
        _read_until(wsb, "presence.snapshot")
        flood = WS_TYPING_MAX * 3
        for _ in range(flood):
            wsa.send_json({"type": "typing", "payload": {"chat_id": chat_id}})
        wsa.send_json(
            {
                "type": "message.send",
                "payload": {"chat_id": chat_id, "text": "кінець", "client_msg_id": "fence"},
            }
        )
        typing_seen = 0
        for _ in range(flood + 10):
            frame = wsb.receive_json()
            if frame["type"] == "typing":
                typing_seen += 1
            elif frame["type"] == "message.new":
                break

    assert typing_seen < flood, "typing was not throttled at all"
    assert typing_seen <= WS_TYPING_MAX, f"{typing_seen} frames passed a limit of {WS_TYPING_MAX}"


def test_blank_messages_are_rejected(client):
    suffix = uuid.uuid4().hex[:8]
    tok, _ = signup_sync(client)

    with _ws(client, tok) as ws:
        _read_until(ws, "presence.snapshot")
        for label, text in [("spaces", "   "), ("newlines", "\n\n\n"), ("zero-width", "​​")]:
            ws.send_json(
                {
                    "type": "message.send",
                    "payload": {"chat_id": str(uuid.uuid4()), "text": text, "client_msg_id": label},
                }
            )
            error = _read_until(ws, "error")[-1]
            assert error["payload"]["message"] == "invalid payload", f"{label} was accepted"
            assert error["payload"]["client_msg_id"] == label

        b_tok, b_id = signup_sync(client)
        chat_id = client.post(
            "/api/chats", json={"user_id": b_id}, headers={"Authorization": f"Bearer {tok}"}
        ).json()["id"]
        ws.send_json(
            {
                "type": "message.send",
                "payload": {"chat_id": chat_id, "text": "  Привіт  ", "client_msg_id": "ok"},
            }
        )
        _read_until(ws, "message.ack")

    rows = client.get(
        f"/api/chats/{chat_id}/messages", headers={"Authorization": f"Bearer {tok}"}
    ).json()["messages"]
    assert rows[0]["original_text"] == "Привіт"


def _upload_a_photo(client, token: str) -> str:
    from conftest import tiny_jpeg

    response = client.post(
        "/api/attachments",
        content=tiny_jpeg(),
        headers={
            "Authorization": f"Bearer {token}",
            "content-type": "image/jpeg",
            "x-file-name": "photo.jpg",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def reachable_by(client, token: str, attachment_id: str) -> int:
    return client.get(
        f"/api/attachments/{attachment_id}",
        headers={"Authorization": f"Bearer {token}"},
        follow_redirects=False,
    ).status_code


def _send_and_drain(ws, frames: list[dict], stop_at: str) -> list[dict]:
    for frame in frames:
        ws.send_json(frame)
    seen = []
    for _ in range(20):
        frame = ws.receive_json()
        seen.append(frame)
        if frame["type"] == "message.ack" and frame["payload"]["client_msg_id"] == stop_at:
            break
    return seen


def test_a_photo_with_no_caption_is_a_message(client):
    tok, _ = signup_sync(client)
    b_tok, b_id = signup_sync(client)
    chat_id = client.post(
        "/api/chats", json={"user_id": b_id}, headers={"Authorization": f"Bearer {tok}"}
    ).json()["id"]
    attachment_id = _upload_a_photo(client, tok)

    with _ws(client, tok) as ws:
        _read_until(ws, "presence.snapshot")
        seen = _send_and_drain(
            ws,
            [
                {
                    "type": "message.send",
                    "payload": {
                        "chat_id": chat_id,
                        "attachment_id": attachment_id,
                        "client_msg_id": "photo",
                    },
                },
                {
                    "type": "message.send",
                    "payload": {"chat_id": chat_id, "text": "після", "client_msg_id": "fence"},
                },
            ],
            stop_at="fence",
        )

    acked = [f for f in seen if f["type"] == "message.ack" and f["payload"]["client_msg_id"] == "photo"]
    assert acked, f"the photo was refused: {[f['payload'].get('message') for f in seen]}"
    rows = client.get(
        f"/api/chats/{chat_id}/messages", headers={"Authorization": f"Bearer {tok}"}
    ).json()["messages"]
    assert [r["original_text"] for r in rows] == ["після", ""], "newest first"
    assert reachable_by(client, b_tok, attachment_id) == 302, (
        "the file never reached the message: the recipient still cannot see it"
    )


def test_a_photo_with_no_caption_is_never_queued_for_translation(client, monkeypatch):
    queued: list[str] = []

    async def spy(message_id):
        queued.append(str(message_id))

    monkeypatch.setattr(ws_routes, "enqueue_translation", spy)
    tok, _ = signup_sync(client)
    b_tok, b_id = signup_sync(client)
    chat_id = client.post(
        "/api/chats", json={"user_id": b_id}, headers={"Authorization": f"Bearer {tok}"}
    ).json()["id"]
    attachment_id = _upload_a_photo(client, tok)

    with _ws(client, tok) as ws:
        _read_until(ws, "presence.snapshot")
        seen = _send_and_drain(
            ws,
            [
                {
                    "type": "message.send",
                    "payload": {
                        "chat_id": chat_id,
                        "attachment_id": attachment_id,
                        "client_msg_id": "photo",
                    },
                },
                {
                    "type": "message.send",
                    "payload": {
                        "chat_id": chat_id,
                        "text": "з підписом",
                        "client_msg_id": "caption",
                    },
                },
                {
                    "type": "message.send",
                    "payload": {"chat_id": chat_id, "text": "після", "client_msg_id": "fence"},
                },
            ],
            stop_at="fence",
        )

    sent = {
        f["payload"]["client_msg_id"]: f["payload"]["message_id"]
        for f in seen
        if f["type"] == "message.ack"
    }
    assert sent["photo"] not in queued, "a picture was put in the translation queue"
    assert sent["caption"] in queued, "the caption was skipped along with it"


def _upload_a_recording(client, token: str) -> str:
    from conftest import tiny_m4a

    response = client.post(
        "/api/attachments",
        content=tiny_m4a(),
        headers={
            "Authorization": f"Bearer {token}",
            "content-type": "audio/mp4",
            "x-file-name": "voice.m4a",
            "x-audio-duration-ms": "23400",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_a_voice_message_is_never_queued_for_translation_and_never_waits_for_one(
    client, monkeypatch
):
    queued: list[str] = []

    async def spy(message_id):
        queued.append(str(message_id))

    monkeypatch.setattr(ws_routes, "enqueue_translation", spy)
    tok, _ = signup_sync(client)
    b_tok, b_id = signup_sync(client)
    chat_id = client.post(
        "/api/chats", json={"user_id": b_id}, headers={"Authorization": f"Bearer {tok}"}
    ).json()["id"]
    attachment_id = _upload_a_recording(client, tok)

    with _ws(client, tok) as ws:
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
            ],
            stop_at="fence",
        )

    sent = {
        f["payload"]["client_msg_id"]: f["payload"]["message_id"]
        for f in seen
        if f["type"] == "message.ack"
    }
    assert sent["voice"] not in queued, "a voice message was put in the translation queue"
    rows = client.get(
        f"/api/chats/{chat_id}/messages", headers={"Authorization": f"Bearer {b_tok}"}
    ).json()["messages"]
    voice = next(r for r in rows if r["id"] == sent["voice"])
    assert voice["translation_pending"] is False
    assert voice["attachment"]["kind"] == "audio"
    assert voice["attachment"]["duration_ms"] == 23_400


def test_the_live_frame_carries_the_file_the_bubble_needs(client):

    tok, _ = signup_sync(client)
    b_tok, b_id = signup_sync(client)
    chat_id = client.post(
        "/api/chats", json={"user_id": b_id}, headers={"Authorization": f"Bearer {tok}"}
    ).json()["id"]
    attachment_id = _upload_a_photo(client, tok)

    with _ws(client, b_tok) as reader:
        _read_until(reader, "presence.snapshot")
        with _ws(client, tok) as sender:
            _read_until(sender, "presence.snapshot")
            sender.send_json(
                {
                    "type": "message.send",
                    "payload": {
                        "chat_id": chat_id,
                        "attachment_id": attachment_id,
                        "client_msg_id": "photo",
                    },
                }
            )
            sender.send_json(
                {
                    "type": "message.send",
                    "payload": {"chat_id": chat_id, "text": "після", "client_msg_id": "fence"},
                }
            )
            arrived = []
            for _ in range(20):
                frame = reader.receive_json()
                if frame["type"] == "message.new":
                    arrived.append(frame["payload"])
                    if frame["payload"]["text"] == "після":
                        break

    photo = [p for p in arrived if p["client_msg_id"] == "photo"]
    assert photo, f"the photo never arrived: {[p.get('text') for p in arrived]}"
    attachment = photo[0]["attachment"]
    assert attachment["id"] == attachment_id
    assert attachment["kind"] == "image"
    assert attachment["width"] and attachment["height"], "the bubble cannot reserve space"
    assert "storage_key" not in attachment
    assert [p for p in arrived if p["text"] == "після"][0]["attachment"] is None


def test_a_photo_reaches_everyone_who_is_offline_whatever_they_read(client, monkeypatch):
    sent: list[tuple[list, str, str]] = []

    monkeypatch.setattr(
        ws_routes.push,
        "notify_offline_later",
        lambda ids, chat_id, sender, content=None: sent.append(
            ([str(i) for i in ids], str(chat_id), str(sender))
        ),
    )
    tok, sender_id = signup_sync(client)
    reader_tok, reader_id = signup_sync(client)
    switched = client.patch(
        "/api/users/me",
        json={"reading_language": "fr"},
        headers={"Authorization": f"Bearer {reader_tok}"},
    )
    assert switched.status_code == 200 and switched.json()["reading_language"] == "fr", (
        "the reader must genuinely read in another language, or this test proves nothing"
    )
    chat_id = client.post(
        "/api/chats", json={"user_id": reader_id}, headers={"Authorization": f"Bearer {tok}"}
    ).json()["id"]
    attachment_id = _upload_a_photo(client, tok)

    with _ws(client, tok) as ws:
        _read_until(ws, "presence.snapshot")
        _send_and_drain(
            ws,
            [
                {
                    "type": "message.send",
                    "payload": {
                        "chat_id": chat_id,
                        "attachment_id": attachment_id,
                        "client_msg_id": "photo",
                    },
                },
                {
                    "type": "message.send",
                    "payload": {"chat_id": chat_id, "text": "після", "client_msg_id": "fence"},
                },
            ],
            stop_at="fence",
        )

    photo_pushes = [
        (ids, pushed_chat) for ids, pushed_chat, by in sent if pushed_chat == chat_id
    ]
    assert {by for _, pushed_chat, by in sent if pushed_chat == chat_id} == {sender_id}, (
        "the push must name who sent the photo"
    )
    assert photo_pushes, f"the photo pushed nothing: {sent}"
    assert reader_id in photo_pushes[0][0], "a reader in another language was left out"
    assert sender_id not in photo_pushes[0][0], "the sender was notified of their own message"


def test_a_voice_message_reaches_everyone_who_is_offline_whatever_they_read(client, monkeypatch):
    sent: list[tuple[list, str, str]] = []

    monkeypatch.setattr(
        ws_routes.push,
        "notify_offline_later",
        lambda ids, chat_id, sender, content=None: sent.append(
            ([str(i) for i in ids], str(chat_id), str(sender))
        ),
    )
    tok, sender_id = signup_sync(client)
    reader_tok, reader_id = signup_sync(client)
    switched = client.patch(
        "/api/users/me",
        json={"reading_language": "fr"},
        headers={"Authorization": f"Bearer {reader_tok}"},
    )
    assert switched.status_code == 200 and switched.json()["reading_language"] == "fr", (
        "the reader must genuinely read in another language, or this test proves nothing"
    )
    chat_id = client.post(
        "/api/chats", json={"user_id": reader_id}, headers={"Authorization": f"Bearer {tok}"}
    ).json()["id"]
    attachment_id = _upload_a_recording(client, tok)

    with _ws(client, tok) as ws:
        _read_until(ws, "presence.snapshot")
        _send_and_drain(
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
            ],
            stop_at="fence",
        )

    voice_pushes = [(ids, pushed_chat) for ids, pushed_chat, by in sent if pushed_chat == chat_id]
    assert {by for _, pushed_chat, by in sent if pushed_chat == chat_id} == {sender_id}
    assert voice_pushes, f"the voice message pushed nothing: {sent}"
    assert any(reader_id in ids for ids, _ in voice_pushes), (
        "a reader in another language was left out"
    )
    assert all(sender_id not in ids for ids, _ in voice_pushes), (
        "the sender was notified of their own message"
    )


def _send_and_collect_pushes(client, monkeypatch, frames_for):
    sent: list[tuple[list, object]] = []
    monkeypatch.setattr(
        ws_routes.push,
        "notify_offline_later",
        lambda ids, chat_id, sender, content=None: sent.append(
            ([str(i) for i in ids], content)
        ),
    )

    async def no_worker(message_id):
        return None

    monkeypatch.setattr(ws_routes, "enqueue_translation", no_worker)
    tok, _ = signup_sync(client)
    reader_tok, reader_id = signup_sync(client)
    for who in (tok, reader_tok):
        client.patch(
            "/api/users/me",
            json={"reading_language": "uk"},
            headers={"Authorization": f"Bearer {who}"},
        )
    chat_id = client.post(
        "/api/chats", json={"user_id": reader_id}, headers={"Authorization": f"Bearer {tok}"}
    ).json()["id"]
    frames = frames_for(client, tok, chat_id)
    with _ws(client, tok) as ws:
        _read_until(ws, "presence.snapshot")
        _send_and_drain(ws, frames, stop_at="fence")
    return reader_id, sent


def _fence(chat_id):
    return {
        "type": "message.send",
        "payload": {"chat_id": chat_id, "text": "після", "client_msg_id": "fence"},
    }


def test_a_reader_of_the_original_is_pushed_the_text_as_it_was_written(client, monkeypatch):
    from app.services.push import PushContent

    reader_id, sent = _send_and_collect_pushes(
        client,
        monkeypatch,
        lambda c, tok, chat_id: [
            {
                "type": "message.send",
                "payload": {"chat_id": chat_id, "text": "Зустріч о 14:00", "client_msg_id": "t"},
            },
            _fence(chat_id),
        ],
    )

    assert ([reader_id], PushContent(text="Зустріч о 14:00")) in sent


def test_a_voice_message_pushes_its_length_to_everyone_but_the_sender(client, monkeypatch):
    from app.services.push import PushContent

    holder = {}

    def frames(c, tok, chat_id):
        holder["attachment"] = _upload_a_recording(c, tok)
        return [
            {
                "type": "message.send",
                "payload": {
                    "chat_id": chat_id,
                    "attachment_id": holder["attachment"],
                    "client_msg_id": "v",
                },
            },
            _fence(chat_id),
        ]

    reader_id, sent = _send_and_collect_pushes(client, monkeypatch, frames)

    assert ([reader_id], PushContent(voice_ms=23_400)) in sent


def test_a_photo_without_a_caption_is_still_a_plain_knock(client, monkeypatch):
    holder = {}

    def frames(c, tok, chat_id):
        holder["attachment"] = _upload_a_photo(c, tok)
        return [
            {
                "type": "message.send",
                "payload": {
                    "chat_id": chat_id,
                    "attachment_id": holder["attachment"],
                    "client_msg_id": "p",
                },
            },
            _fence(chat_id),
        ]

    reader_id, sent = _send_and_collect_pushes(client, monkeypatch, frames)

    assert ([reader_id], None) in sent


def test_someone_elses_file_cannot_be_sent(client):
    tok, _ = signup_sync(client)
    b_tok, b_id = signup_sync(client)
    chat_id = client.post(
        "/api/chats", json={"user_id": b_id}, headers={"Authorization": f"Bearer {tok}"}
    ).json()["id"]
    theirs = _upload_a_photo(client, b_tok)
    assert reachable_by(client, tok, theirs) == 404, "it was already visible before sending"

    with _ws(client, tok) as ws:
        _read_until(ws, "presence.snapshot")
        seen = _send_and_drain(
            ws,
            [
                {
                    "type": "message.send",
                    "payload": {
                        "chat_id": chat_id,
                        "text": "look at this",
                        "attachment_id": theirs,
                        "client_msg_id": "stolen",
                    },
                },
                {
                    "type": "message.send",
                    "payload": {"chat_id": chat_id, "text": "після", "client_msg_id": "fence"},
                },
            ],
            stop_at="fence",
        )

    refused = [
        f for f in seen
        if f["type"] == "error" and f["payload"].get("client_msg_id") == "stolen"
    ]
    assert refused, f"the file was accepted: {[f['type'] for f in seen]}"
    assert "attachment" in refused[0]["payload"]["message"], (
        f"refused for the wrong reason: {refused[0]['payload']['message']}"
    )
    rows = client.get(
        f"/api/chats/{chat_id}/messages", headers={"Authorization": f"Bearer {tok}"}
    ).json()["messages"]
    assert [r["original_text"] for r in rows] == ["після"]


def test_logout_all_closes_an_already_open_socket(client, monkeypatch):
    monkeypatch.setattr(ws_routes, "_REVALIDATE_SECONDS", 0.2)
    suffix = uuid.uuid4().hex[:8]
    tok, _ = signup_sync(client)

    with pytest.raises(WebSocketDisconnect):
        with _ws(client, tok) as ws:
            _read_until(ws, "presence.snapshot")
            assert client.post(
                "/api/users/me/logout-all", headers={"Authorization": f"Bearer {tok}"}
            ).status_code == 204
            for _ in range(50):
                ws.receive_json()


def test_logout_all_tells_the_open_socket_at_once_not_at_the_next_check(client, monkeypatch):
    monkeypatch.setattr(ws_routes, "_REVALIDATE_SECONDS", 3600)
    tok, _ = signup_sync(client)

    with _ws(client, tok) as ws:
        _read_until(ws, "presence.snapshot")
        assert client.post(
            "/api/users/me/logout-all", headers={"Authorization": f"Bearer {tok}"}
        ).status_code == 204

        assert _read_until(ws, "session.revoked")[-1]["type"] == "session.revoked"


def test_the_revoked_frame_is_a_courtesy_the_version_check_is_the_lock(client):
    tok, _ = signup_sync(client)
    auth = {"Authorization": f"Bearer {tok}"}

    assert client.post("/api/users/me/logout-all", headers=auth).status_code == 204

    assert client.get("/api/users/me", headers=auth).status_code == 401


def test_ws_realtime_delivery_and_auth(client):
    suffix = uuid.uuid4().hex[:8]
    a_tok, _ = signup_sync(client)
    b_tok, b_id = signup_sync(client)
    chat_id = client.post(
        "/api/chats", json={"user_id": b_id}, headers={"Authorization": f"Bearer {a_tok}"}
    ).json()["id"]

    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/api/ws") as bad:
            bad.send_json({"type": "auth", "payload": {"token": "garbage.token"}})
            bad.receive_json()

    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/api/ws") as bad:
            bad.send_json({"type": "message.send", "payload": {}})
            bad.receive_json()

    with _ws(client, a_tok) as wsa, _ws(client, b_tok) as wsb:
        wsa.send_json(
            {
                "type": "message.send",
                "payload": {"chat_id": chat_id, "text": "hello", "client_msg_id": "c1"},
            }
        )
        a_frames = _read_until(wsa, "message.ack")
        a_frames += _read_until(wsa, "message.new")
        b_frames = _read_until(wsb, "message.new")

    a_types = [f["type"] for f in a_frames]
    assert "message.ack" in a_types and "message.new" in a_types
    new_frame = next(f for f in b_frames if f["type"] == "message.new")
    assert new_frame["payload"]["text"] == "hello"
    assert new_frame["payload"]["client_msg_id"] == "c1"


def test_a_failed_translation_enqueue_is_not_reported_as_a_send_failure(client, monkeypatch):
    from app.api.ws import routes

    async def _boom(_message_id):
        raise RuntimeError("redis is down")

    monkeypatch.setattr(routes, "enqueue_translation", _boom)

    suffix = uuid.uuid4().hex[:8]
    a_tok, _ = signup_sync(client)
    b_tok, b_id = signup_sync(client)
    chat_id = client.post(
        "/api/chats", json={"user_id": b_id}, headers={"Authorization": f"Bearer {a_tok}"}
    ).json()["id"]

    with _ws(client, a_tok) as ws:
        _read_until(ws, "presence.snapshot")
        ws.send_json(
            {
                "type": "message.send",
                "payload": {"chat_id": chat_id, "text": "привіт", "client_msg_id": "kept"},
            }
        )
        frames = _read_until(ws, "message.new")

    types = [f["type"] for f in frames]
    assert "message.ack" in types and "message.new" in types
    assert "error" not in types, f"the send was reported as failed: {frames}"


def test_a_failure_during_setup_does_not_leave_a_phantom_socket(client, monkeypatch):
    from app.api.ws import routes
    from app.services.presence import hub

    async def _boom(*args, **kwargs):
        raise RuntimeError("redis publish failed")

    monkeypatch.setattr(routes, "_send_presence_snapshot", _boom)

    suffix = uuid.uuid4().hex[:8]
    tok, user_id = signup_sync(client)

    try:
        with _ws(client, tok) as ws:
            ws.receive_json()
    except Exception:
        pass

    assert uuid.UUID(user_id) not in hub._conns or not hub._conns[uuid.UUID(user_id)]


def test_a_language_change_reaches_the_open_socket(client):
    suffix = uuid.uuid4().hex[:8]
    a_tok, _ = signup_sync(client)
    b_tok, b_id = signup_sync(client)
    a_auth = {"Authorization": f"Bearer {a_tok}"}
    chat_id = client.post("/api/chats", json={"user_id": b_id}, headers=a_auth).json()["id"]

    with _ws(client, a_tok) as ws:
        _read_until(ws, "presence.snapshot")

        client.patch("/api/users/me", json={"reading_language": "de"}, headers=a_auth)
        ws.send_json(
            {"type": "message.send", "payload": {"chat_id": chat_id, "text": "42", "client_msg_id": "l8"}}
        )
        first = _read_until(ws, "message.new")[-1]
        assert first["payload"]["source_lang"] == "de"

        client.patch("/api/users/me", json={"reading_language": "pl"}, headers=a_auth)
        ws.send_json(
            {"type": "message.send", "payload": {"chat_id": chat_id, "text": "42", "client_msg_id": "l8b"}}
        )
        second = _read_until(ws, "message.new")[-1]
        assert second["payload"]["source_lang"] == "pl", "the socket kept a stale user"


def test_language_change_reaches_only_the_persons_own_devices(client):
    a_tok, a_id = signup_sync(client)
    b_tok, b_id = signup_sync(client)
    a_auth = {"Authorization": f"Bearer {a_tok}"}
    b_auth = {"Authorization": f"Bearer {b_tok}"}
    chat_id = client.post("/api/chats", json={"user_id": b_id}, headers=a_auth).json()["id"]

    with _ws(client, a_tok) as wsa, _ws(client, b_tok) as b_phone, _ws(client, b_tok) as b_laptop:
        for ws in (wsa, b_phone, b_laptop):
            _read_until(ws, "presence.snapshot")

        r = client.patch("/api/users/me", json={"reading_language": "fr"}, headers=b_auth)
        assert r.status_code == 200

        seen_by_a = _ping_and_read(b_phone, wsa, chat_id, "lang-a")
        assert not any(f["type"] in ("chat.event", "user.updated") for f in seen_by_a), (
            "the other person must not hear about someone else's language"
        )
        seen_by_laptop = _read_until(b_laptop, "user.updated")
        assert seen_by_laptop[-1]["payload"] == {
            "user_id": b_id,
            "reading_language": "fr",
            "understood_languages": [],
        }
        assert not any(f["type"] == "chat.event" for f in seen_by_laptop)


def test_frame_budget_allows_up_to_limit_then_denies_and_resets(monkeypatch):
    clock = {"t": 1000.0}
    monkeypatch.setattr(ws_routes.time, "monotonic", lambda: clock["t"])

    budget = ws_routes._FrameBudget(limit=3, window=10)
    assert [budget.allow() for _ in range(3)] == [True, True, True]
    assert budget.allow() is False
    clock["t"] += 10
    assert budget.allow() is True


def test_a_frame_flood_closes_the_socket(client, monkeypatch):
    monkeypatch.setattr(ws_routes, "_FRAME_MAX", 5)
    suffix = uuid.uuid4().hex[:8]
    tok, _ = signup_sync(client)

    with pytest.raises(WebSocketDisconnect):
        with _ws(client, tok) as ws:
            _read_until(ws, "presence.snapshot")
            for _ in range(ws_routes._FRAME_MAX + 3):
                ws.send_json({"type": "typing", "payload": {"chat_id": str(uuid.uuid4())}})
            for _ in range(50):
                ws.receive_json()


async def test_watch_session_survives_a_transient_db_error(monkeypatch):
    monkeypatch.setattr(ws_routes, "_REVALIDATE_SECONDS", 0.01)

    class _DummySession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

    monkeypatch.setattr(ws_routes, "SessionLocal", lambda: _DummySession())

    calls = {"n": 0}

    async def fake_auth(session, token):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("db restarting")
        return None

    monkeypatch.setattr(ws_routes, "authenticate_token", fake_auth)

    class _FakeWS:
        def __init__(self):
            self.closed = None

        async def close(self, code):
            self.closed = code

    ws = _FakeWS()
    await asyncio.wait_for(ws_routes._watch_session(ws, "tok"), timeout=2)

    assert ws.closed == 4401
    assert calls["n"] == 2


def test_a_socket_from_another_site_is_refused_at_the_handshake(client, monkeypatch):
    monkeypatch.setattr(settings, "cors_origins", ["https://verba.example"])

    with pytest.raises(WebSocketDisconnect) as refused:
        with client.websocket_connect(
            "/api/ws", headers={"origin": "https://evil.example"}
        ) as ws:
            ws.receive_text()

    assert refused.value.code == 4403


def test_the_origin_we_serve_is_let_through(client, monkeypatch):
    monkeypatch.setattr(settings, "cors_origins", ["https://verba.example"])
    token, _ = signup_sync(client, "Origin")

    with client.websocket_connect(
        "/api/ws", headers={"origin": "https://verba.example"}
    ) as ws:
        ws.send_json({"type": "auth", "payload": {"token": token}})
        ws.send_json({"type": "nonsense", "payload": {}})
        assert _read_until(ws, "error")[-1]["payload"]["message"] == "unknown frame type"


def test_the_page_we_serve_is_let_through_without_being_listed(client, monkeypatch):
    monkeypatch.setattr(settings, "cors_origins", ["https://somewhere.else"])
    token, _ = signup_sync(client, "SameOrigin")

    with client.websocket_connect(
        "/api/ws", headers={"origin": "http://testserver", "host": "testserver"}
    ) as ws:
        ws.send_json({"type": "auth", "payload": {"token": token}})
        ws.send_json({"type": "nonsense", "payload": {}})
        assert _read_until(ws, "error")[-1]["payload"]["message"] == "unknown frame type"


def test_another_site_cannot_borrow_the_host_it_was_sent_to(client, monkeypatch):
    monkeypatch.setattr(settings, "cors_origins", ["https://somewhere.else"])

    with pytest.raises(WebSocketDisconnect) as refused:
        with client.websocket_connect(
            "/api/ws", headers={"origin": "https://evil.example", "host": "testserver"}
        ) as ws:
            ws.receive_text()

    assert refused.value.code == 4403


def test_a_client_that_sends_no_origin_is_not_a_browser_and_is_let_through(client, monkeypatch):
    monkeypatch.setattr(settings, "cors_origins", ["https://verba.example"])
    token, _ = signup_sync(client, "Native")

    with client.websocket_connect("/api/ws") as ws:
        ws.send_json({"type": "auth", "payload": {"token": token}})
        ws.send_json({"type": "nonsense", "payload": {}})
        assert _read_until(ws, "error")[-1]["payload"]["message"] == "unknown frame type"


DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def _docx_bytes(text: str = "привіт") -> bytes:
    import zipfile
    from io import BytesIO

    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr(
            "word/document.xml",
            f'<w:document xmlns:w="{_W}"><w:body><w:p><w:r><w:t>{text}</w:t>'
            "</w:r></w:p></w:body></w:document>",
        )
    return buffer.getvalue()


def _upload_a_document(client, token: str) -> str:
    from urllib.parse import quote

    response = client.post(
        "/api/attachments",
        content=_docx_bytes(),
        headers={
            "Authorization": f"Bearer {token}",
            "content-type": DOCX,
            "x-file-name": quote("Договір.docx"),
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


class _Upper:
    async def translate(self, req):
        from app.services.translation.base import TranslationResult
        from app.services.translation.prompts import number_units, read_numbered

        return TranslationResult(
            text=number_units([line.upper() for line in read_numbered(req.text)]),
            provider="fake",
            model="fake-model",
            input_tokens=1,
            output_tokens=1,
        )


def _translate_it(attachment_id: str, target_lang: str) -> None:
    from sqlalchemy import NullPool, select
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from app.models import DocumentTranslation
    from app.services.documents import worker

    async def run():
        engine = create_async_engine(settings.database_url, poolclass=NullPool)
        maker = async_sessionmaker(engine, expire_on_commit=False)
        borrowed, worker.SessionLocal = worker.SessionLocal, maker
        try:
            async with maker() as session:
                row_id = await session.scalar(
                    select(DocumentTranslation.id).where(
                        DocumentTranslation.attachment_id == uuid.UUID(attachment_id),
                        DocumentTranslation.target_lang == target_lang,
                    )
                )
            await worker.translate_document(row_id, _Upper())
        finally:
            worker.SessionLocal = borrowed
            await engine.dispose()

    asyncio.run(run())


def _a_group_with_a_document(client):
    sender, _ = signup_sync(client, "Sender")
    german, german_id = signup_sync(client, "German")
    french, french_id = signup_sync(client, "French")
    for token, language in ((german, "de"), (french, "fr")):
        client.patch(
            "/api/users/me",
            json={"reading_language": language},
            headers={"Authorization": f"Bearer {token}"},
        )
    chat_id = client.post(
        "/api/chats/group",
        json={"user_ids": [german_id, french_id], "title": "Contracts"},
        headers={"Authorization": f"Bearer {sender}"},
    ).json()["id"]
    attachment_id = _upload_a_document(client, sender)

    with _ws(client, sender) as ws:
        _read_until(ws, "presence.snapshot")
        ws.send_json(
            {
                "type": "message.send",
                "payload": {
                    "chat_id": chat_id,
                    "attachment_id": attachment_id,
                    "client_msg_id": "doc",
                },
            }
        )
        _read_until(ws, "message.ack")
    return sender, german, french, chat_id, attachment_id


def test_a_translated_document_reaches_the_readers_of_that_language_only(client):
    sender, german, french, chat_id, attachment_id = _a_group_with_a_document(client)
    client.post(
        f"/api/attachments/{attachment_id}/translate",
        headers={"Authorization": f"Bearer {german}"},
    )

    with _ws(client, german) as reads_german, _ws(client, french) as reads_french:
        _read_until(reads_german, "presence.snapshot")
        _read_until(reads_french, "presence.snapshot")

        _translate_it(attachment_id, "de")

        told = _read_until(reads_german, "document.translated")[-1]
        with _ws(client, sender) as writes:
            _read_until(writes, "presence.snapshot")
            writes.send_json(
                {
                    "type": "message.send",
                    "payload": {"chat_id": chat_id, "text": "по", "client_msg_id": "fence"},
                }
            )
            seen_by_french = _read_until(reads_french, "message.new", max_frames=12)

    assert told["payload"]["attachment_id"] == attachment_id
    assert told["payload"]["chat_id"] == chat_id
    assert told["payload"]["target_lang"] == "de"
    assert told["payload"]["message_id"]
    assert [f["type"] for f in seen_by_french if f["type"].startswith("document.")] == [], (
        "the French reader was told about a German translation"
    )


def test_the_eleventh_socket_of_one_account_is_closed(client):
    from contextlib import ExitStack

    from app.services.presence import MAX_CONNECTIONS_PER_USER

    token, _ = signup_sync(client)
    with ExitStack() as open_sockets:
        for _ in range(MAX_CONNECTIONS_PER_USER):
            ws = open_sockets.enter_context(_ws(client, token))
            _read_until(ws, "presence.snapshot")

        with pytest.raises(WebSocketDisconnect) as refused:
            with _ws(client, token) as one_too_many:
                one_too_many.receive_json()

    assert refused.value.code == 4429


def _send(ws, chat_id, client_msg_id, text="hi"):
    ws.send_json(
        {
            "type": "message.send",
            "payload": {"chat_id": chat_id, "text": text, "client_msg_id": client_msg_id},
        }
    )


def _history(client, token, chat_id):
    page = client.get(
        f"/api/chats/{chat_id}/messages", headers={"Authorization": f"Bearer {token}"}
    ).json()
    return page["messages"]


def test_a_send_repeated_after_a_lost_ack_makes_one_message(client):
    a_tok, _ = signup_sync(client)
    b_tok, b_id = signup_sync(client)
    chat_id = client.post(
        "/api/chats", json={"user_id": b_id}, headers={"Authorization": f"Bearer {a_tok}"}
    ).json()["id"]

    with _ws(client, a_tok) as wsa, _ws(client, b_tok) as wsb:
        _send(wsa, chat_id, "resent")
        first = _read_until(wsa, "message.ack")[-1]["payload"]["message_id"]

        _send(wsa, chat_id, "resent")
        again = _read_until(wsa, "message.ack", max_frames=12)[-1]["payload"]["message_id"]

        _send(wsa, chat_id, "marker", text="marker")
        seen = []
        while True:
            frame = wsb.receive_json()
            seen.append(frame)
            if frame["type"] == "message.new" and frame["payload"]["client_msg_id"] == "marker":
                break

    delivered = [f for f in seen if f["type"] == "message.new" and f["payload"]["client_msg_id"] == "resent"]
    assert again == first
    assert len(delivered) == 1
    assert [m["original_text"] for m in _history(client, a_tok, chat_id)].count("hi") == 1


def test_a_refused_send_can_be_retried_under_the_same_id(client):
    a_tok, _ = signup_sync(client)
    b_tok, b_id = signup_sync(client)
    chat_id = client.post(
        "/api/chats", json={"user_id": b_id}, headers={"Authorization": f"Bearer {a_tok}"}
    ).json()["id"]

    with _ws(client, a_tok) as wsa:
        _send(wsa, str(uuid.uuid4()), "second-try")
        assert _read_until(wsa, "error")[-1]["payload"]["client_msg_id"] == "second-try"

        _send(wsa, chat_id, "second-try")
        ack = _read_until(wsa, "message.ack")[-1]

    assert ack["payload"]["client_msg_id"] == "second-try"
    assert len(_history(client, a_tok, chat_id)) == 1


def test_the_same_id_from_two_people_is_two_messages(client):
    a_tok, _ = signup_sync(client)
    b_tok, b_id = signup_sync(client)
    chat_id = client.post(
        "/api/chats", json={"user_id": b_id}, headers={"Authorization": f"Bearer {a_tok}"}
    ).json()["id"]

    with _ws(client, a_tok) as wsa, _ws(client, b_tok) as wsb:
        _send(wsa, chat_id, "shared-id")
        _read_until(wsa, "message.ack")
        _send(wsb, chat_id, "shared-id")
        _read_until(wsb, "message.ack")

    assert len(_history(client, a_tok, chat_id)) == 2


def test_a_failure_after_the_message_was_saved_does_not_let_the_retry_copy_it(client, monkeypatch):
    from app.api.ws import routes

    real_readers = routes.chat_service.readers_of
    failures = []

    async def _once(session, message):
        if not failures:
            failures.append(message.id)
            raise RuntimeError("database went away after the commit")
        return await real_readers(session, message)

    a_tok, _ = signup_sync(client)
    b_tok, b_id = signup_sync(client)
    chat_id = client.post(
        "/api/chats", json={"user_id": b_id}, headers={"Authorization": f"Bearer {a_tok}"}
    ).json()["id"]

    with _ws(client, a_tok) as wsa:
        _read_until(wsa, "presence.snapshot")
        monkeypatch.setattr(routes.chat_service, "readers_of", _once)
        _send(wsa, chat_id, "half-done")
        assert _read_until(wsa, "error")[-1]["payload"]["client_msg_id"] == "half-done"

        _send(wsa, chat_id, "half-done")
        ack = _read_until(wsa, "message.ack")[-1]

    history = _history(client, a_tok, chat_id)
    assert len(history) == 1
    assert ack["payload"]["message_id"] == history[0]["id"]


def test_a_claim_on_a_message_still_being_written_expires_quickly(client, monkeypatch):
    from app.api.ws import routes

    seen_ttl = []
    real_store = routes._store

    async def _watching(user, websocket, payload, sent_key):
        seen_ttl.append(await routes.redis_client.ttl(sent_key))
        return await real_store(user, websocket, payload, sent_key)

    monkeypatch.setattr(routes, "_store", _watching)

    a_tok, _ = signup_sync(client)
    b_tok, b_id = signup_sync(client)
    chat_id = client.post(
        "/api/chats", json={"user_id": b_id}, headers={"Authorization": f"Bearer {a_tok}"}
    ).json()["id"]

    with _ws(client, a_tok) as wsa:
        _send(wsa, chat_id, "crash-window")
        _read_until(wsa, "message.ack")

    assert 0 < seen_ttl[0] <= routes.CLAIM_TTL_SECONDS


def test_a_reader_with_translation_off_is_pushed_at_once_not_after_a_translation(
    client, monkeypatch
):
    sent: list[list[str]] = []
    monkeypatch.setattr(
        ws_routes.push,
        "notify_offline_later",
        lambda ids, chat_id, sender, content=None: sent.append(sorted(str(i) for i in ids)),
    )
    queued: list = []

    async def no_worker(message_id):
        queued.append(message_id)

    monkeypatch.setattr(ws_routes, "enqueue_translation", no_worker)
    tok, _ = signup_sync(client)
    off_tok, off_id = signup_sync(client)
    on_tok, on_id = signup_sync(client)
    for reader_tok in (off_tok, on_tok):
        client.patch(
            "/api/users/me",
            json={"reading_language": "fr"},
            headers={"Authorization": f"Bearer {reader_tok}"},
        )
    client.patch(
        "/api/users/me",
        json={"realtime_translation_enabled": False},
        headers={"Authorization": f"Bearer {off_tok}"},
    )
    chat_id = client.post(
        "/api/chats/group",
        json={"title": "t", "user_ids": [off_id, on_id]},
        headers={"Authorization": f"Bearer {tok}"},
    ).json()["id"]

    with _ws(client, tok) as ws:
        _read_until(ws, "presence.snapshot")
        _send_and_drain(
            ws,
            [
                {
                    "type": "message.send",
                    "payload": {"chat_id": chat_id, "text": "Привіт усім", "client_msg_id": "m1"},
                },
                {
                    "type": "message.send",
                    "payload": {"chat_id": chat_id, "text": "ще", "client_msg_id": "fence"},
                },
            ],
            stop_at="fence",
        )

    assert sent[0] == [off_id], "only the reader who will get no translation is pushed now"
    assert queued, "the reader who wants it still has a translation coming, and its push with it"


def test_a_live_message_carries_the_style_it_was_sent_in(client):
    a_tok, _ = signup_sync(client)
    b_tok, b_id = signup_sync(client)
    a_auth = {"Authorization": f"Bearer {a_tok}"}
    chat_id = client.post("/api/chats", json={"user_id": b_id}, headers=a_auth).json()["id"]
    styled = client.patch(
        f"/api/chats/{chat_id}/style", json={"style_preference": "gentle"}, headers=a_auth
    )
    assert styled.status_code == 200

    with _ws(client, a_tok) as wsa, _ws(client, b_tok) as wsb:
        for ws in (wsa, wsb):
            _read_until(ws, "presence.snapshot")
        new = [f for f in _ping_and_read(wsa, wsb, chat_id, "styled") if f["type"] == "message.new"]

    assert new[-1]["payload"]["style"] == "gentle", (
        "without it the sender's own bubble has no ring until the history is reloaded"
    )
