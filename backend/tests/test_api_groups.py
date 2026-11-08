import uuid

import pytest
from starlette.testclient import TestClient

from app.main import app
from conftest import signup_sync


@pytest.fixture(scope="module")
def client():
    from app.core.config import settings

    was = settings.role
    settings.role = "api"
    with TestClient(app) as test_client:
        yield test_client
    settings.role = was


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def three(client):
    a_tok, a_id = signup_sync(client, "Olena")
    b_tok, b_id = signup_sync(client, "Pierre")
    c_tok, c_id = signup_sync(client, "Marek")
    return dict(
        a=_auth(a_tok),
        b=_auth(b_tok),
        c=_auth(c_tok),
        a_tok=a_tok,
        b_tok=b_tok,
        c_tok=c_tok,
        a_id=a_id,
        b_id=b_id,
        c_id=c_id,
    )


def _send(client, token: str, chat_id: str, text: str = "Привіт усім") -> str:
    with client.websocket_connect("/api/ws") as ws:
        ws.send_json({"type": "auth", "payload": {"token": token}})
        ws.send_json(
            {
                "type": "message.send",
                "payload": {"chat_id": chat_id, "text": text, "client_msg_id": uuid.uuid4().hex},
            }
        )
        for _ in range(8):
            frame = ws.receive_json()
            if frame["type"] == "message.ack":
                return frame["payload"]["message_id"]
    raise AssertionError("the message was never acknowledged")


def _make_group(client, three, *ids, title="Реліз"):
    return client.post(
        "/api/chats/group", json={"title": title, "user_ids": list(ids)}, headers=three["a"]
    )


def _capture_frames(monkeypatch) -> list[tuple[set, dict]]:
    from app.services.presence import hub

    seen: list[tuple[set, dict]] = []

    async def _capture(user_ids, frame):
        seen.append((set(user_ids), frame))

    monkeypatch.setattr(hub, "send_to_users", _capture)
    return seen


def _capture_fanout(monkeypatch) -> list[tuple[set, str]]:
    from app.services.presence import hub

    seen: list[tuple[set, str]] = []

    async def _capture(user_ids, frame):
        seen.append((set(user_ids), frame["type"]))

    monkeypatch.setattr(hub, "send_to_users", _capture)
    return seen


def _chat_ids(client, auth) -> set[str]:
    return {c["id"] for c in client.get("/api/chats", headers=auth).json()}


class TestCreating:

    def test_it_comes_back_named_with_everyone_in_it(self, client, three):
        r = _make_group(client, three, three["b_id"], three["c_id"])

        assert r.status_code == 201
        body = r.json()
        assert body["type"] == "group"
        assert body["title"] == "Реліз"
        assert {p["id"] for p in body["participants"]} == {
            three["a_id"], three["b_id"], three["c_id"]
        }

    def test_everyone_named_finds_it_in_their_own_list(self, client, three):
        chat_id = _make_group(client, three, three["b_id"], three["c_id"]).json()["id"]

        for auth in (three["a"], three["b"], three["c"]):
            assert chat_id in _chat_ids(client, auth)

    def test_a_blank_title_is_refused(self, client, three):
        r = client.post(
            "/api/chats/group",
            json={"title": "   ", "user_ids": [three["b_id"]]},
            headers=three["a"],
        )

        assert r.status_code == 422

    def test_a_padded_title_is_trimmed_not_rejected(self, client, three):
        r = _make_group(client, three, three["b_id"], title="  Обід  ")

        assert r.json()["title"] == "Обід"

    def test_the_same_person_named_twice_is_one_member(self, client, three):
        r = client.post(
            "/api/chats/group",
            json={
                "title": "Дубль",
                "user_ids": [three["b_id"], three["b_id"], three["a_id"]],
            },
            headers=three["a"],
        )

        assert r.status_code == 201
        assert {p["id"] for p in r.json()["participants"]} == {three["a_id"], three["b_id"]}

    def test_an_empty_member_list_is_refused(self, client, three):
        r = client.post(
            "/api/chats/group", json={"title": "Порожньо", "user_ids": []}, headers=three["a"]
        )

        assert r.status_code == 422

    def test_it_needs_a_token(self, client, three):
        r = client.post(
            "/api/chats/group", json={"title": "Анонім", "user_ids": [three["b_id"]]}
        )

        assert r.status_code == 401


class TestMembership:

    def test_a_member_adds_someone_and_they_get_the_chat(self, client, three):
        chat_id = _make_group(client, three, three["b_id"]).json()["id"]

        r = client.post(
            f"/api/chats/{chat_id}/members",
            json={"user_ids": [three["c_id"]]},
            headers=three["b"],
        )

        assert r.status_code == 201
        assert chat_id in _chat_ids(client, three["c"])

    def test_the_newcomer_reads_what_was_said_before_they_arrived(self, client, three):
        chat_id = _make_group(client, three, three["b_id"]).json()["id"]
        _send(client, three["a_tok"], chat_id, "Домовились на вівторок")

        client.post(
            f"/api/chats/{chat_id}/members",
            json={"user_ids": [three["c_id"]]},
            headers=three["a"],
        )

        page = client.get(f"/api/chats/{chat_id}/messages", headers=three["c"]).json()
        assert [m["original_text"] for m in page["messages"]] == ["Домовились на вівторок"]

    def test_the_newcomer_is_told_the_chat_exists_the_others_only_that_it_changed(
        self, client, three, monkeypatch
    ):
        chat_id = _make_group(client, three, three["b_id"]).json()["id"]
        frames = _capture_fanout(monkeypatch)

        client.post(
            f"/api/chats/{chat_id}/members",
            json={"user_ids": [three["c_id"]]},
            headers=three["a"],
        )

        by_type = {kind: ids for ids, kind in frames}
        assert by_type["chat.created"] == {uuid.UUID(three["c_id"])}
        assert by_type["chat.updated"] == {uuid.UUID(three["a_id"]), uuid.UUID(three["b_id"])}

    def test_leaving_takes_it_off_your_list_and_leaves_it_on_theirs(self, client, three):
        chat_id = _make_group(client, three, three["b_id"], three["c_id"]).json()["id"]

        r = client.delete(f"/api/chats/{chat_id}/members/{three['b_id']}", headers=three["b"])

        assert r.status_code == 204
        assert chat_id not in _chat_ids(client, three["b"])
        assert chat_id in _chat_ids(client, three["a"])

    def test_the_one_removed_is_told_the_chat_is_gone(self, client, three, monkeypatch):
        chat_id = _make_group(client, three, three["b_id"], three["c_id"]).json()["id"]
        frames = _capture_fanout(monkeypatch)

        client.delete(f"/api/chats/{chat_id}/members/{three['c_id']}", headers=three["a"])

        by_type = {kind: ids for ids, kind in frames}
        assert by_type["chat.deleted"] == {uuid.UUID(three["c_id"])}
        assert uuid.UUID(three["c_id"]) not in by_type["chat.updated"]

    def test_someone_removed_can_no_longer_read_the_history(self, client, three):
        chat_id = _make_group(client, three, three["b_id"], three["c_id"]).json()["id"]

        client.delete(f"/api/chats/{chat_id}/members/{three['c_id']}", headers=three["a"])

        r = client.get(f"/api/chats/{chat_id}/messages", headers=three["c"])
        assert r.status_code == 404

    def test_an_outsider_cannot_add_themselves(self, client, three):
        chat_id = _make_group(client, three, three["b_id"]).json()["id"]

        r = client.post(
            f"/api/chats/{chat_id}/members",
            json={"user_ids": [three["c_id"]]},
            headers=three["c"],
        )

        assert r.status_code == 404

    def test_an_outsider_cannot_remove_a_member(self, client, three):
        chat_id = _make_group(client, three, three["b_id"]).json()["id"]

        r = client.delete(f"/api/chats/{chat_id}/members/{three['b_id']}", headers=three["c"])

        assert r.status_code == 404


class TestRenaming:

    def test_a_member_renames_it_and_everyone_sees_the_new_name(self, client, three):
        chat_id = _make_group(client, three, three["b_id"]).json()["id"]

        r = client.patch(
            f"/api/chats/{chat_id}/title", json={"title": "Спринт 4"}, headers=three["b"]
        )

        assert r.status_code == 200
        listed = client.get("/api/chats", headers=three["a"]).json()
        assert next(c for c in listed if c["id"] == chat_id)["title"] == "Спринт 4"

    def test_an_outsider_cannot_rename_it(self, client, three):
        chat_id = _make_group(client, three, three["b_id"]).json()["id"]

        r = client.patch(
            f"/api/chats/{chat_id}/title", json={"title": "Захоплено"}, headers=three["c"]
        )

        assert r.status_code == 404

    def test_a_direct_chat_cannot_be_renamed(self, client, three):
        chat_id = client.post(
            "/api/chats", json={"user_id": three["b_id"]}, headers=three["a"]
        ).json()["id"]

        r = client.patch(
            f"/api/chats/{chat_id}/title", json={"title": "Не група"}, headers=three["a"]
        )

        assert r.status_code == 400


class TestSystemLines:

    def _events(self, client, auth, chat_id):
        return client.get(f"/api/chats/{chat_id}/messages", headers=auth).json()["events"]

    def test_adding_someone_shows_a_line_naming_both(self, client, three):
        chat_id = _make_group(client, three, three["b_id"]).json()["id"]

        client.post(
            f"/api/chats/{chat_id}/members",
            json={"user_ids": [three["c_id"]]},
            headers=three["a"],
        )

        (event,) = self._events(client, three["a"], chat_id)
        assert event["kind"] == "member_added"
        assert event["actor_name"] == "Olena"
        assert event["target_name"] == "Marek"

    def test_the_newcomer_sees_the_line_about_themselves(self, client, three):
        chat_id = _make_group(client, three, three["b_id"]).json()["id"]

        client.post(
            f"/api/chats/{chat_id}/members",
            json={"user_ids": [three["c_id"]]},
            headers=three["a"],
        )

        (event,) = self._events(client, three["c"], chat_id)
        assert event["target_name"] == "Marek"

    def test_leaving_shows_a_different_line_than_being_removed(self, client, three):
        chat_id = _make_group(client, three, three["b_id"], three["c_id"]).json()["id"]

        client.delete(f"/api/chats/{chat_id}/members/{three['c_id']}", headers=three["a"])
        client.delete(f"/api/chats/{chat_id}/members/{three['b_id']}", headers=three["b"])

        kinds = [e["kind"] for e in self._events(client, three["a"], chat_id)]
        assert sorted(kinds) == ["member_left", "member_removed"]

    def test_the_line_reaches_everyone_still_in_the_room_at_once(self, client, three, monkeypatch):
        chat_id = _make_group(client, three, three["b_id"]).json()["id"]
        frames = _capture_frames(monkeypatch)

        client.post(
            f"/api/chats/{chat_id}/members",
            json={"user_ids": [three["c_id"]]},
            headers=three["a"],
        )

        (recipients, frame) = next((r, f) for r, f in frames if f["type"] == "chat.event")
        assert recipients == {uuid.UUID(three[k]) for k in ("a_id", "b_id", "c_id")}
        assert frame["payload"]["target_name"] == "Marek"

    def test_the_one_removed_is_not_told_about_their_own_removal(self, client, three, monkeypatch):
        chat_id = _make_group(client, three, three["b_id"], three["c_id"]).json()["id"]
        frames = _capture_frames(monkeypatch)

        client.delete(f"/api/chats/{chat_id}/members/{three['c_id']}", headers=three["a"])

        (recipients, _) = next((r, f) for r, f in frames if f["type"] == "chat.event")
        assert uuid.UUID(three["c_id"]) not in recipients
        assert recipients == {uuid.UUID(three["a_id"]), uuid.UUID(three["b_id"])}

    def test_renaming_shows_a_line_with_the_new_name_in_it(self, client, three):
        chat_id = _make_group(client, three, three["b_id"], title="Старе").json()["id"]

        client.patch(f"/api/chats/{chat_id}/title", json={"title": "Реліз"}, headers=three["b"])

        (event,) = self._events(client, three["a"], chat_id)
        assert event["kind"] == "group_renamed"
        assert event["actor_name"] == "Pierre"
        assert event["title"] == "Реліз"
        assert event["target_name"] is None

    def test_renaming_it_to_what_it_is_already_called_leaves_no_line(self, client, three):
        chat_id = _make_group(client, three, three["b_id"], title="Реліз").json()["id"]

        client.patch(f"/api/chats/{chat_id}/title", json={"title": "Реліз"}, headers=three["a"])

        assert self._events(client, three["a"], chat_id) == []

    def test_the_rename_line_reaches_everyone_in_the_room(self, client, three, monkeypatch):
        chat_id = _make_group(client, three, three["b_id"], three["c_id"]).json()["id"]
        frames = _capture_frames(monkeypatch)

        client.patch(f"/api/chats/{chat_id}/title", json={"title": "Обід"}, headers=three["a"])

        (recipients, frame) = next((r, f) for r, f in frames if f["type"] == "chat.event")
        assert recipients == {uuid.UUID(three[k]) for k in ("a_id", "b_id", "c_id")}
        assert frame["payload"]["title"] == "Обід"

    def test_a_direct_chat_never_gets_a_membership_line(self, client, three):
        chat_id = client.post(
            "/api/chats", json={"user_id": three["b_id"]}, headers=three["a"]
        ).json()["id"]

        assert self._events(client, three["a"], chat_id) == []


class TestWhoWroteIt:

    def _page(self, client, headers, chat_id):
        return client.get(f"/api/chats/{chat_id}/messages", headers=headers).json()

    def test_a_removed_member_still_names_the_messages_they_wrote(self, client, three):
        chat_id = _make_group(client, three, three["b_id"], three["c_id"]).json()["id"]
        _send(client, three["b_tok"], chat_id)
        client.delete(f"/api/chats/{chat_id}/members/{three['b_id']}", headers=three["a"])

        page = self._page(client, three["a"], chat_id)

        chats = client.get("/api/chats", headers=three["a"]).json()
        room = next(c for c in chats if c["id"] == chat_id)
        assert three["b_id"] not in [p["id"] for p in room["participants"]]
        assert {s["id"]: s["display_name"] for s in page["senders"]}[three["b_id"]] == "Pierre"

    def test_the_roster_covers_every_author_on_the_page(self, client, three):
        chat_id = _make_group(client, three, three["b_id"], three["c_id"]).json()["id"]
        _send(client, three["b_tok"], chat_id)
        _send(client, three["c_tok"], chat_id, "Ще одне")

        page = self._page(client, three["a"], chat_id)

        assert {s["id"] for s in page["senders"]} == {three["b_id"], three["c_id"]}

    def test_an_empty_chat_carries_an_empty_roster_rather_than_every_user(self, client, three):
        chat_id = _make_group(client, three, three["b_id"]).json()["id"]

        assert self._page(client, three["a"], chat_id)["senders"] == []
