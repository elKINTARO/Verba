import asyncio
import datetime as dt
import json
import uuid

import pytest
import pytest_asyncio
from sqlalchemy import select, text, update

from app.api.ws import routes as ws_routes
from app.core.errors import LastAdminError
from app.main import app
from app.models import Attachment, ContentReport, Message, MessageTranslation, User
from app.services import attachments as attachments_service
from app.services import content_reports, push
from app.services import users as users_service
from app.services.auth import authenticate_token
from app.services.presence import hub
from conftest import forget_what_orm_remembers, signup, sms_capture

START = dt.datetime(2026, 10, 1, 9, 0, tzinfo=dt.timezone.utc)


@pytest.fixture(autouse=True)
def quiet_admin_push(monkeypatch):
    monkeypatch.setattr(push, "notify_admins_later", lambda: None)


ADMIN_PATHS = {
    "/api/admin/content-reports",
    "/api/admin/content-reports/{report_id}/dismiss",
    "/api/admin/content-reports/{report_id}/remove",
    "/api/admin/content-reports/{report_id}/ban",
    "/api/admin/content-reports/{report_id}/unban",
    "/api/admin/content-reports/{report_id}/attachment",
}


async def _make_admin(session, user_id):
    await session.execute(text("UPDATE users SET is_admin = true WHERE id = :id"), {"id": user_id})
    await session.commit()
    forget_what_orm_remembers(session)


async def _post(session, chat_id, author_id, body, minute):
    message = Message(
        chat_id=uuid.UUID(chat_id),
        sender_id=uuid.UUID(author_id),
        source_lang="uk",
        original_text=body,
        created_at=START + dt.timedelta(minutes=minute),
    )
    session.add(message)
    await session.flush()
    session.add(
        MessageTranslation(
            message_id=message.id,
            target_lang="en",
            translated_text=f"[en] {body}",
            provider="claude",
            model="claude-haiku-4-5",
        )
    )
    await session.commit()
    return message


async def _report(client, scene, message, reason="harassment"):
    sent = await client.post(
        f"/api/chats/{scene['chat_id']}/messages/{message.id}/report-content",
        json={"reason": reason, "comment": "Пише так щодня"},
        headers=scene["reporter"],
    )
    assert sent.status_code == 204
    return await _report_id(scene, message)


async def _report_id(scene, message):
    from app.db.session import SessionLocal

    async with SessionLocal() as other:
        return await other.scalar(
            select(ContentReport.id).where(
                ContentReport.message_id == message.id,
                ContentReport.reporter_id == uuid.UUID(scene["reporter_id"]),
            )
        )


@pytest_asyncio.fixture
async def scene(client, session, admin):
    author_id, author = await signup(client, "Pierre")
    reporter_id, reporter = await signup(client, "Olena")
    await client.patch("/api/users/me", json={"reading_language": "en"}, headers=reporter)
    chat = (await client.post("/api/chats", json={"user_id": reporter_id}, headers=author)).json()
    admin_id, admin_auth = admin
    return dict(
        chat_id=chat["id"],
        author_id=author_id,
        author=author,
        reporter_id=reporter_id,
        reporter=reporter,
        admin_id=admin_id,
        admin=admin_auth,
    )


@pytest_asyncio.fixture
async def reported(client, session, scene):
    message = await _post(session, scene["chat_id"], scene["author_id"], "Ти ніхто", 5)
    return dict(
        scene,
        message_id=message.id,
        report_id=await _report(client, scene, message),
    )


async def _act(client, reported, action, auth=None):
    return await client.post(
        f"/api/admin/content-reports/{reported['report_id']}/{action}",
        headers=auth or reported["admin"],
    )


async def _queue(client, reported, status="new"):
    rows = (
        await client.get(f"/api/admin/content-reports?status={status}", headers=reported["admin"])
    ).json()
    return [row for row in rows if row["id"] == str(reported["report_id"])]


async def _status(session, reported):
    session.expire_all()
    return await session.scalar(
        select(ContentReport.status).where(ContentReport.id == reported["report_id"])
    )


async def _history(client, reported):
    r = await client.get(
        f"/api/chats/{reported['chat_id']}/messages", headers=reported["reporter"]
    )
    return {m["id"]: m for m in r.json()["messages"]}


class _Recorder:
    def __init__(self, monkeypatch):
        self.frames: list[tuple[set, dict]] = []

        async def spy(user_ids, frame):
            self.frames.append((set(map(str, user_ids)), frame))

        monkeypatch.setattr(hub, "send_to_users", spy)


def test_every_content_report_route_is_one_the_admin_walk_covers():
    assert ADMIN_PATHS <= set(app.openapi()["paths"])


async def test_the_queue_shows_the_report_with_the_message_and_what_came_before(
    client, session, scene
):
    await _post(session, scene["chat_id"], scene["author_id"], "Привіт", 1)
    message = await _post(session, scene["chat_id"], scene["author_id"], "Ти ніхто", 2)
    await _report(client, scene, message)
    reported = dict(scene, report_id=await _report_id(scene, message))

    [row] = await _queue(client, reported)

    assert (row["reason"], row["comment"], row["status"]) == (
        "harassment",
        "Пише так щодня",
        "open",
    )
    assert (row["reporter_name"], row["reported_name"]) == ("Olena", "Pierre")
    assert row["message"]["original_text"] == "Ти ніхто"
    assert row["message"]["translated_text"] == "[en] Ти ніхто"
    assert [line["original_text"] for line in row["context"]] == ["Привіт"]


async def test_the_queue_carries_no_phone_number(client, reported):
    r = await client.get("/api/admin/content-reports", headers=reported["admin"])

    assert r.status_code == 200
    assert "+38" not in r.text


async def test_a_plain_user_gets_nothing_from_the_queue(client, reported):
    r = await client.get("/api/admin/content-reports", headers=reported["reporter"])

    assert r.status_code == 403


async def test_the_queue_stays_open_when_sign_up_is(client, reported, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "invite_only", False)

    r = await client.get("/api/admin/content-reports", headers=reported["admin"])

    assert r.status_code == 200


async def test_dismissing_closes_the_report_and_leaves_the_message(client, session, reported):
    done = await _act(client, reported, "dismiss")

    assert done.status_code == 204
    assert await _queue(client, reported) == []
    [row] = await _queue(client, reported, "reviewed")
    assert row["status"] == "dismissed" and row["reviewed_at"] is not None
    message = (await _history(client, reported))[str(reported["message_id"])]
    assert message["original_text"] == "Ти ніхто" and message["deleted_at"] is None


async def test_a_report_dealt_with_cannot_be_dealt_with_again(client, reported):
    await _act(client, reported, "dismiss")

    for action in ("dismiss", "remove", "ban"):
        assert (await _act(client, reported, action)).status_code == 409
    [row] = await _queue(client, reported, "reviewed")
    assert row["status"] == "dismissed"


async def test_a_report_that_is_not_there_is_a_404(client, reported):
    missing = dict(reported, report_id=uuid.uuid4())

    for action in ("dismiss", "remove", "ban", "unban"):
        assert (await _act(client, missing, action)).status_code == 404


@pytest.mark.parametrize("action", ["dismiss", "remove", "ban", "unban"])
async def test_a_plain_user_cannot_act_on_a_report(client, reported, action):
    r = await _act(client, reported, action, auth=reported["reporter"])

    assert r.status_code == 403
    assert await _status_after(reported) == "open"


async def _status_after(reported):
    from app.db.session import SessionLocal

    async with SessionLocal() as other:
        return await other.scalar(
            select(ContentReport.status).where(ContentReport.id == reported["report_id"])
        )


async def test_removing_deletes_the_message_for_everyone_and_closes_the_report(
    client, session, reported
):
    done = await _act(client, reported, "remove")

    assert done.status_code == 204
    gone = (await _history(client, reported))[str(reported["message_id"])]
    assert gone["deleted_at"] is not None and gone["original_text"] == ""
    assert await _status(session, reported) == "removed"
    assert (
        await session.scalar(
            select(MessageTranslation.id).where(
                MessageTranslation.message_id == reported["message_id"]
            )
        )
        is None
    )


async def test_removing_tells_the_chat_what_the_author_deleting_would_have(
    client, session, reported, monkeypatch
):
    other = await _post(session, reported["chat_id"], reported["author_id"], "Свою", 6)
    first = _Recorder(monkeypatch)
    await client.delete(
        f"/api/chats/{reported['chat_id']}/messages/{other.id}?scope=everyone",
        headers=reported["author"],
    )
    by_author = first.frames

    second = _Recorder(monkeypatch)
    await _act(client, reported, "remove")

    [(who, frame)] = second.frames
    [(author_who, author_frame)] = by_author
    assert who == author_who == {reported["author_id"], reported["reporter_id"]}
    assert frame["type"] == author_frame["type"] == "message.deleted"
    assert frame["payload"] == {
        "message_id": str(reported["message_id"]),
        "chat_id": reported["chat_id"],
    }


async def test_removing_erases_the_file_as_well(client, session, reported, monkeypatch):
    key = f"test/{uuid.uuid4()}"
    session.add(
        Attachment(
            owner_id=uuid.UUID(reported["author_id"]),
            message_id=reported["message_id"],
            kind="file",
            storage_key=key,
            file_name="threat.pdf",
            content_type="application/pdf",
            size_bytes=10,
        )
    )
    await session.commit()
    erased: list[str] = []

    async def spy(keys, *_args, **_kwargs):
        erased.extend(keys)

    monkeypatch.setattr(attachments_service, "erase_objects", spy)

    await _act(client, reported, "remove")

    assert erased == [key]
    assert (
        await session.scalar(
            select(Attachment.id).where(Attachment.message_id == reported["message_id"])
        )
        is None
    )


async def test_removing_a_message_the_author_already_deleted_still_closes_the_report(
    client, session, reported, monkeypatch
):
    await client.delete(
        f"/api/chats/{reported['chat_id']}/messages/{reported['message_id']}?scope=everyone",
        headers=reported["author"],
    )
    recorder = _Recorder(monkeypatch)

    done = await _act(client, reported, "remove")

    assert done.status_code == 204
    assert await _status(session, reported) == "removed"
    assert recorder.frames == []


async def test_banning_removes_the_message_closes_the_report_and_marks_the_account(
    client, session, reported
):
    done = await _act(client, reported, "ban")

    assert done.status_code == 204
    assert await _status(session, reported) == "banned"
    gone = (await _history(client, reported))[str(reported["message_id"])]
    assert gone["deleted_at"] is not None
    session.expire_all()
    author = await session.get(User, uuid.UUID(reported["author_id"]))
    assert author.banned_at is not None


async def test_a_banned_accounts_old_token_is_refused_with_its_own_code(client, reported):
    await _act(client, reported, "ban")

    r = await client.get("/api/users/me", headers=reported["author"])

    assert r.status_code == 403
    assert r.json()["error"]["code"] == "account_banned"


async def test_a_ban_takes_the_devices_and_the_panel(client, session, reported):
    await _make_admin(session, reported["author_id"])
    await client.post(
        "/api/devices",
        json={"push_token": f"ExponentPushToken[{uuid.uuid4().hex}]", "platform": "ios"},
        headers=reported["author"],
    )

    await _act(client, reported, "ban")

    session.expire_all()
    author = await session.get(User, uuid.UUID(reported["author_id"]))
    assert author.is_admin is False
    assert author.token_version == 1
    left = await session.scalar(
        text("SELECT count(*) FROM devices WHERE user_id = :id"), {"id": reported["author_id"]}
    )
    assert left == 0


async def test_a_ban_tells_the_open_socket_at_once(client, reported, monkeypatch):
    recorder = _Recorder(monkeypatch)

    await _act(client, reported, "ban")

    assert (
        {reported["author_id"]},
        {"type": "session.revoked", "payload": {}},
    ) in recorder.frames


async def test_the_other_reports_on_the_same_person_stay_in_the_queue(client, session, reported):
    other = await _post(session, reported["chat_id"], reported["author_id"], "Ще раз", 6)
    other_id = await _report(client, reported, other, "spam")

    await _act(client, reported, "ban")

    rows = (
        await client.get("/api/admin/content-reports", headers=reported["admin"])
    ).json()
    assert [row["id"] for row in rows if row["id"] == str(other_id)] == [str(other_id)]
    assert [row["author_banned"] for row in rows if row["id"] == str(other_id)] == [True]


async def test_an_administrator_cannot_ban_themselves(client, session, scene):
    chat = (
        await client.post(
            "/api/chats", json={"user_id": scene["reporter_id"]}, headers=scene["admin"]
        )
    ).json()
    own = await _post(session, chat["id"], scene["admin_id"], "Скаржтесь", 2)
    reported = dict(scene, chat_id=chat["id"], message_id=own.id)
    reported["report_id"] = await _report(client, reported, own)

    r = await _act(client, reported, "ban")

    assert r.status_code == 409
    assert await _status_after(reported) == "open"


async def test_banning_a_second_administrator_takes_their_panel_and_keeps_the_first(
    client, session, reported
):
    await _make_admin(session, reported["author_id"])

    done = await _act(client, reported, "ban")

    assert done.status_code == 204
    session.expire_all()
    assert (await session.get(User, uuid.UUID(reported["admin_id"]))).is_admin is True
    assert (await session.get(User, uuid.UUID(reported["author_id"]))).is_admin is False


async def test_the_last_administrator_cannot_be_banned(client, session, admin):
    admin_id, _ = admin
    await session.execute(
        text("UPDATE users SET is_admin = false WHERE id != :id"), {"id": admin_id}
    )
    await session.commit()

    with pytest.raises(LastAdminError):
        await users_service.ban(session, uuid.UUID(admin_id))

    session.expire_all()
    assert (await session.get(User, uuid.UUID(admin_id))).banned_at is None


async def _sign_in(client, session, reported, code=None):
    phone = await session.scalar(
        select(User.phone).where(User.id == uuid.UUID(reported["author_id"]))
    )
    await client.post("/api/auth/phone/request-code", json={"phone": phone})
    return await client.post(
        "/api/auth/phone/verify", json={"phone": phone, "code": code or sms_capture.last_code()}
    )


async def test_a_banned_account_cannot_sign_in_with_the_right_code(client, session, reported):
    await _act(client, reported, "ban")

    r = await _sign_in(client, session, reported)

    assert r.status_code == 403
    assert r.json()["error"]["code"] == "account_banned"
    assert "access_token" not in r.text


async def test_a_wrong_code_on_a_banned_number_is_an_ordinary_wrong_code(client, session, reported):
    await _act(client, reported, "ban")
    phone = await session.scalar(
        select(User.phone).where(User.id == uuid.UUID(reported["author_id"]))
    )
    await client.post("/api/auth/phone/request-code", json={"phone": phone})
    right = sms_capture.last_code()
    wrong = "0000" if right != "0000" else "1111"

    r = await client.post("/api/auth/phone/verify", json={"phone": phone, "code": wrong})

    assert r.status_code == 401
    assert r.json()["error"]["code"] != "account_banned"


async def test_a_banned_token_cannot_open_a_socket(client, session, reported):
    token = reported["author"]["Authorization"].removeprefix("Bearer ")
    await _act(client, reported, "ban")

    class _Socket:
        cookies: dict = {}

        async def receive_text(self):
            return json.dumps({"type": "auth", "payload": {"token": token}})

    assert await ws_routes._authenticate(_Socket()) is None


async def test_the_session_watcher_closes_a_socket_whose_account_was_banned(
    client, session, reported, monkeypatch
):
    token = reported["author"]["Authorization"].removeprefix("Bearer ")
    await _act(client, reported, "ban")
    monkeypatch.setattr(ws_routes, "_REVALIDATE_SECONDS", 0.01)

    class _Socket:
        closed = None

        async def close(self, code):
            self.closed = code

    socket = _Socket()
    await asyncio.wait_for(ws_routes._watch_session(socket, token), timeout=2)

    assert socket.closed == 4401


async def test_a_token_for_a_banned_account_is_named_not_just_refused(client, session, reported):
    token = reported["author"]["Authorization"].removeprefix("Bearer ")
    await _act(client, reported, "ban")

    from app.core.errors import AccountBannedError

    with pytest.raises(AccountBannedError):
        await authenticate_token(session, token)


async def test_lifting_the_ban_lets_them_sign_in_again_with_a_fresh_token(
    client, session, reported
):
    await _act(client, reported, "ban")

    lifted = await _act(client, reported, "unban")

    assert lifted.status_code == 204
    r = await _sign_in(client, session, reported)
    assert r.status_code == 200
    fresh = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert (await client.get("/api/users/me", headers=fresh)).status_code == 200
    assert (await client.get("/api/users/me", headers=reported["author"])).status_code == 401


async def test_lifting_the_ban_leaves_the_report_banned_and_the_message_gone(
    client, session, reported
):
    await _act(client, reported, "ban")

    await _act(client, reported, "unban")

    assert await _status(session, reported) == "banned"
    [row] = await _queue(client, reported, "reviewed")
    assert (row["author_banned"], row["can_unban"]) == (False, False)
    gone = (await _history(client, reported))[str(reported["message_id"])]
    assert gone["deleted_at"] is not None


async def test_lifting_a_ban_that_was_never_made_is_refused(client, reported):
    await _act(client, reported, "dismiss")

    assert (await _act(client, reported, "unban")).status_code == 409


async def _with_file(session, reported, name="evidence.pdf"):
    session.add(
        Attachment(
            owner_id=uuid.UUID(reported["author_id"]),
            message_id=reported["message_id"],
            kind="file",
            storage_key=f"att/{uuid.uuid4()}",
            file_name=name,
            content_type="application/pdf",
            size_bytes=10,
        )
    )
    await session.commit()


async def test_the_administrator_gets_a_link_to_the_reported_file(client, session, reported):
    await _with_file(session, reported)

    r = await client.get(
        f"/api/admin/content-reports/{reported['report_id']}/attachment",
        headers=reported["admin"],
    )

    assert r.status_code == 200
    assert r.json()["url"].startswith("memory://att/")


async def _with_recording(session, reported):
    session.add(
        Attachment(
            owner_id=uuid.UUID(reported["author_id"]),
            message_id=reported["message_id"],
            kind="audio",
            storage_key=f"att/{uuid.uuid4()}",
            file_name="voice.m4a",
            content_type="audio/mp4",
            size_bytes=48_000,
            duration_ms=23_400,
        )
    )
    await session.commit()


async def test_the_administrator_can_listen_to_a_reported_recording(client, session, reported):
    await _with_recording(session, reported)

    r = await client.get(
        f"/api/admin/content-reports/{reported['report_id']}/attachment",
        headers=reported["admin"],
    )

    assert r.status_code == 200
    assert r.json()["url"].startswith("memory://att/")
    assert "disposition=inline" in r.json()["url"]


async def test_the_queue_shows_a_recording_as_one_and_says_it_can_be_opened(
    client, session, scene
):
    message = await _post(session, scene["chat_id"], scene["author_id"], "", 5)
    reported = dict(scene, message_id=message.id)
    await _with_recording(session, reported)
    reported["report_id"] = await _report(client, scene, message)

    [row] = await _queue(client, reported)

    assert row["attachment"] == {"kind": "audio", "file_name": "voice.m4a"}
    assert row["message"]["original_text"] == ""
    assert row["file_available"] is True


async def test_a_report_without_a_file_has_no_link(client, reported):
    r = await client.get(
        f"/api/admin/content-reports/{reported['report_id']}/attachment",
        headers=reported["admin"],
    )

    assert r.status_code == 404


async def test_a_file_whose_message_was_deleted_has_no_link(client, session, reported):
    await _with_file(session, reported)
    await session.execute(
        update(Message).where(Message.id == reported["message_id"]).values(deleted_at=START)
    )
    await session.commit()

    r = await client.get(
        f"/api/admin/content-reports/{reported['report_id']}/attachment",
        headers=reported["admin"],
    )

    assert r.status_code == 404


async def test_a_link_cannot_be_had_for_a_report_that_is_not_there(client, reported):
    r = await client.get(
        f"/api/admin/content-reports/{uuid.uuid4()}/attachment", headers=reported["admin"]
    )

    assert r.status_code == 404


async def test_only_an_administrator_gets_the_link(client, session, reported):
    await _with_file(session, reported)

    r = await client.get(
        f"/api/admin/content-reports/{reported['report_id']}/attachment",
        headers=reported["reporter"],
    )

    assert r.status_code == 403


async def test_the_queue_says_whether_the_file_can_still_be_opened(client, session, scene):
    message = await _post(session, scene["chat_id"], scene["author_id"], "Дивись", 5)
    reported = dict(scene, message_id=message.id)
    await _with_file(session, reported)
    reported["report_id"] = await _report(client, scene, message)
    [before] = await _queue(client, reported)

    await _act(client, reported, "remove")
    [after] = await _queue(client, reported, "reviewed")

    assert before["attachment"] == {"kind": "file", "file_name": "evidence.pdf"}
    assert (before["file_available"], after["file_available"]) == (True, False)


async def test_a_second_report_after_a_dismissal_puts_it_back_and_pages_the_administrators(
    client, session, reported, monkeypatch
):
    await _act(client, reported, "dismiss")
    pushes = []
    monkeypatch.setattr(push, "notify_admins_later", lambda: pushes.append(1))

    again = await client.post(
        f"/api/chats/{reported['chat_id']}/messages/{reported['message_id']}/report-content",
        json={"reason": "threat"},
        headers=reported["reporter"],
    )

    assert again.status_code == 204
    [row] = await _queue(client, reported)
    assert (row["status"], row["reason"], row["reviewed_at"]) == ("open", "threat", None)
    assert pushes == [1]


async def test_a_second_report_after_a_removal_does_not_reopen_it(
    client, session, reported, monkeypatch
):
    await _act(client, reported, "remove")
    pushes = []
    monkeypatch.setattr(push, "notify_admins_later", lambda: pushes.append(1))

    await client.post(
        f"/api/chats/{reported['chat_id']}/messages/{reported['message_id']}/report-content",
        json={"reason": "threat"},
        headers=reported["reporter"],
    )

    assert await _queue(client, reported) == []
    assert pushes == []


async def test_the_unban_button_is_offered_on_the_one_report_that_holds_the_ban(client, reported):
    await _act(client, reported, "ban")

    [row] = await _queue(client, reported, "reviewed")

    assert (row["status"], row["author_banned"], row["can_unban"]) == ("banned", True, True)


async def test_a_report_that_did_not_end_in_a_ban_offers_no_unban(client, reported):
    await _act(client, reported, "dismiss")

    [row] = await _queue(client, reported, "reviewed")

    assert row["can_unban"] is False


async def test_a_ban_is_lifted_only_from_the_report_behind_the_ban_that_stands(
    client, session, reported
):
    second_message = await _post(session, reported["chat_id"], reported["author_id"], "Ще раз", 6)
    second = dict(reported, report_id=await _report(client, reported, second_message, "spam"))
    await _act(client, reported, "ban")
    await _act(client, reported, "unban")
    await _act(client, second, "ban")

    stale = await _act(client, reported, "unban")

    assert stale.status_code == 409
    session.expire_all()
    assert (await session.get(User, uuid.UUID(reported["author_id"]))).banned_at is not None
    [first_row] = await _queue(client, reported, "reviewed")
    [second_row] = await _queue(client, second, "reviewed")
    assert (first_row["can_unban"], second_row["can_unban"]) == (False, True)
    assert (await _act(client, second, "unban")).status_code == 204


async def test_a_report_without_a_snapshot_shows_as_a_blank_card_and_cannot_jam_the_queue(
    client, session, reported
):
    broken = ContentReport(
        reporter_id=uuid.UUID(reported["reporter_id"]), reason="spam", snapshot={}
    )
    session.add(broken)
    await session.commit()

    rows = (
        await client.get("/api/admin/content-reports", headers=reported["admin"])
    ).json()

    ids = {row["id"] for row in rows}
    assert {str(broken.id), str(reported["report_id"])} <= ids
    [blank] = [row for row in rows if row["id"] == str(broken.id)]
    assert blank["message"]["original_text"] == "" and blank["context"] == []
    done = await client.post(
        f"/api/admin/content-reports/{broken.id}/dismiss", headers=reported["admin"]
    )
    assert done.status_code == 204
