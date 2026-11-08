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


def _send(ws, chat_id, text, client_msg_id):
    ws.send_json(
        {
            "type": "message.send",
            "payload": {"chat_id": chat_id, "text": text, "client_msg_id": client_msg_id},
        }
    )
    return _read_until(ws, "message.ack")["payload"]["message_id"]


@pytest.fixture
def scene(client):
    suffix = uuid.uuid4().hex[:8]
    a_tok, a_id = signup_sync(client)
    b_tok, b_id = signup_sync(client)
    m_tok, m_id = signup_sync(client)
    o_tok, o_id = signup_sync(client)

    a_auth = {"Authorization": f"Bearer {a_tok}"}
    m_auth = {"Authorization": f"Bearer {m_tok}"}

    chat_id = client.post("/api/chats", json={"user_id": b_id}, headers=a_auth).json()["id"]
    with _ws(client, a_tok) as wsa:
        secret_id = _send(client and wsa, chat_id, "IBAN UA00 3333 0000", "s1")

    # Mallory's own, unrelated chat — the vehicle for "my chat id, your message id".
    mallory_chat = client.post("/api/chats", json={"user_id": o_id}, headers=m_auth).json()["id"]

    return dict(
        a_tok=a_tok, a_id=a_id, a_auth=a_auth, b_tok=b_tok, b_id=b_id,
        m_tok=m_tok, m_id=m_id, m_auth=m_auth,
        chat_id=chat_id, secret_id=secret_id, mallory_chat=mallory_chat,
    )


class TestReadingSomeoneElsesConversation:
    def test_history_is_refused(self, client, scene):
        r = client.get(f"/api/chats/{scene['chat_id']}/messages", headers=scene["m_auth"])

        assert r.status_code == 404
        assert "IBAN" not in r.text

    def test_search_does_not_reach_into_it(self, client, scene):
        r = client.get("/api/chats/search", params={"q": "IBAN"}, headers=scene["m_auth"])

        assert r.status_code == 200
        assert r.json()["messages"] == []

    def test_the_chat_is_not_in_her_list(self, client, scene):
        ids = [c["id"] for c in client.get("/api/chats", headers=scene["m_auth"]).json()]

        assert scene["chat_id"] not in ids


class TestWritingIntoSomeoneElsesConversation:
    def test_sending_is_refused(self, client, scene):
        with _ws(client, scene["m_tok"]) as ws:
            ws.send_json(
                {
                    "type": "message.send",
                    "payload": {"chat_id": scene["chat_id"], "text": "hi", "client_msg_id": "x"},
                }
            )
            frame = _read_until(ws, "error")

        assert frame["payload"]["message"] == "not a member of this chat"

    def test_reacting_is_refused(self, client, scene):
        with _ws(client, scene["m_tok"]) as ws:
            ws.send_json(
                {
                    "type": "reaction.set",
                    "payload": {"message_id": scene["secret_id"], "emoji": "👍"},
                }
            )
            frame = _read_until(ws, "error")

        assert frame["payload"]["message"] == "message not found"

    def test_typing_never_reaches_the_members(self, client, scene):
        with _ws(client, scene["a_tok"]) as wsa, _ws(client, scene["m_tok"]) as wsm:
            wsm.send_json({"type": "typing", "payload": {"chat_id": scene["chat_id"]}})
            _send(client and wsa, scene["chat_id"], "still here", "fence")
            frame = wsa.receive_json()

        assert frame["type"] != "typing"

    def test_marking_read_is_refused(self, client, scene):
        r = client.post(f"/api/chats/{scene['chat_id']}/read", headers=scene["m_auth"])

        assert r.status_code == 404

    def test_quoting_a_message_from_another_chat_is_refused(self, client, scene):
        with _ws(client, scene["m_tok"]) as ws:
            ws.send_json(
                {
                    "type": "message.send",
                    "payload": {
                        "chat_id": scene["mallory_chat"],
                        "text": "look at this",
                        "client_msg_id": "q1",
                        "reply_to_id": scene["secret_id"],
                    },
                }
            )
            frame = _read_until(ws, "error")

        assert frame["payload"]["message"] == "quoted message is not in this chat"


class TestChangingSomeoneElsesConversation:
    @pytest.mark.parametrize(
        "method,path,body",
        [
            ("delete", "", None),
            ("patch", "/pin", {"pinned": True}),
            ("patch", "/archive", {"archived": True}),
            ("patch", "/style", {"style_preference": "business"}),
        ],
    )
    def test_settings_are_refused(self, client, scene, method, path, body):
        r = client.request(
            method, f"/api/chats/{scene['chat_id']}{path}", json=body, headers=scene["m_auth"]
        )

        assert r.status_code == 404

    def test_deleting_a_message_is_refused(self, client, scene):
        r = client.delete(
            f"/api/chats/{scene['chat_id']}/messages/{scene['secret_id']}",
            params={"scope": "everyone"},
            headers=scene["m_auth"],
        )

        assert r.status_code == 404

    def test_paying_for_a_translation_is_refused(self, client, scene):
        r = client.post(
            f"/api/chats/{scene['chat_id']}/messages/{scene['secret_id']}/translate",
            headers=scene["m_auth"],
        )

        assert r.status_code == 404


class TestMixingIdsThatDoNotBelongTogether:

    def test_deleting_a_foreign_message_through_my_own_chat(self, client, scene):
        r = client.delete(
            f"/api/chats/{scene['mallory_chat']}/messages/{scene['secret_id']}",
            params={"scope": "me"},
            headers=scene["m_auth"],
        )

        assert r.status_code == 404

    def test_translating_a_foreign_message_through_my_own_chat(self, client, scene):
        r = client.post(
            f"/api/chats/{scene['mallory_chat']}/messages/{scene['secret_id']}/translate",
            headers=scene["m_auth"],
        )

        assert r.status_code == 404


class TestActingAsSomeoneElse:
    def test_a_member_cannot_delete_another_members_message_for_everyone(self, client, scene):
        b_auth = {"Authorization": f"Bearer {scene['b_tok']}"}

        r = client.delete(
            f"/api/chats/{scene['chat_id']}/messages/{scene['secret_id']}",
            params={"scope": "everyone"},
            headers=b_auth,
        )

        assert r.status_code == 403

    def test_renaming_a_contact_in_someone_elses_address_book(self, client, scene):
        client.post("/api/contacts", json={"user_id": scene["b_id"]}, headers=scene["a_auth"])

        r = client.patch(
            f"/api/contacts/{scene['b_id']}", json={"alias": "pwned"}, headers=scene["m_auth"]
        )

        assert r.status_code == 404
        alice_sees = client.get("/api/contacts", headers=scene["a_auth"]).json()["contacts"]
        assert [c["alias"] for c in alice_sees if c["id"] == scene["b_id"]] == [None]

    def test_removing_a_contact_from_someone_elses_address_book(self, client, scene):
        client.post("/api/contacts", json={"user_id": scene["b_id"]}, headers=scene["a_auth"])

        client.delete(f"/api/contacts/{scene['b_id']}", headers=scene["m_auth"])

        still_there = client.get("/api/contacts", headers=scene["a_auth"]).json()["contacts"]
        assert scene["b_id"] in [c["id"] for c in still_there]

    def test_a_push_token_can_only_be_dropped_by_its_own_account(self, client, scene):
        token = f"ExponentPushToken[{uuid.uuid4().hex[:12]}]"
        client.post(
            "/api/devices",
            json={"push_token": token, "platform": "ios"},
            headers=scene["a_auth"],
        )

        r = client.request(
            "DELETE", "/api/devices", json={"push_token": token}, headers=scene["m_auth"]
        )

        assert r.status_code == 204
        again = client.post(
            "/api/devices",
            json={"push_token": token, "platform": "ios"},
            headers=scene["a_auth"],
        )
        assert again.status_code == 204


class TestAcceptedRisks:

    def test_a_push_token_moves_to_whoever_registers_it(self, client, scene):
        token = f"ExponentPushToken[{uuid.uuid4().hex[:12]}]"
        client.post(
            "/api/devices", json={"push_token": token, "platform": "ios"}, headers=scene["a_auth"]
        )

        stolen = client.post(
            "/api/devices", json={"push_token": token, "platform": "ios"}, headers=scene["m_auth"]
        )

        assert stolen.status_code == 204
