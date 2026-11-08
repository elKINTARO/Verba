import datetime as dt
import uuid
from urllib.parse import quote, unquote

import pytest
from sqlalchemy import select

from app.models import Attachment, ChatMember, Message, MessageDeletion, User
from app.services import chat as chat_service

from conftest import signup, tiny_jpeg, tiny_m4a

JPEG = tiny_jpeg()


async def _upload(client, headers) -> str:
    response = await client.post(
        "/api/attachments",
        content=JPEG,
        headers={**headers, "content-type": "image/jpeg", "x-file-name": quote("photo.jpg")},
    )
    return response.json()["id"]


async def _attach(session, attachment_id: str, chat_id: str, sender_id: str) -> Message:
    message = Message(
        chat_id=uuid.UUID(chat_id),
        sender_id=uuid.UUID(sender_id),
        source_lang="en",
        original_text="",
    )
    session.add(message)
    await session.flush()
    attachment = await session.get(Attachment, uuid.UUID(attachment_id))
    attachment.message_id = message.id
    await session.flush()
    return message


async def test_the_uploader_can_fetch_a_file_nobody_has_been_sent_yet(client):
    _, headers = await signup(client)
    attachment_id = await _upload(client, headers)

    response = await client.get(f"/api/attachments/{attachment_id}", headers=headers)

    assert response.status_code == 302
    assert response.headers["location"].startswith("memory://att/")


async def test_a_stranger_cannot_fetch_someone_elses_upload(client):
    _, mine = await signup(client)
    _, theirs = await signup(client)
    attachment_id = await _upload(client, mine)

    response = await client.get(f"/api/attachments/{attachment_id}", headers=theirs)

    assert response.status_code == 404


async def test_everyone_in_the_chat_can_fetch_what_was_sent_there(client, session):
    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    chat_id = (await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)).json()["id"]
    attachment_id = await _upload(client, a_auth)
    await _attach(session, attachment_id, chat_id, a_id)

    response = await client.get(f"/api/attachments/{attachment_id}", headers=b_auth)

    assert response.status_code == 302


async def test_someone_outside_the_chat_still_cannot(client, session):
    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    _, outsider = await signup(client)
    chat_id = (await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)).json()["id"]
    attachment_id = await _upload(client, a_auth)
    await _attach(session, attachment_id, chat_id, a_id)

    response = await client.get(f"/api/attachments/{attachment_id}", headers=outsider)

    assert response.status_code == 404


async def test_leaving_the_chat_takes_the_files_with_it_even_for_the_uploader(client, session):
    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    chat_id = (await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)).json()["id"]
    attachment_id = await _upload(client, a_auth)
    await _attach(session, attachment_id, chat_id, a_id)
    assert (await client.get(f"/api/attachments/{attachment_id}", headers=a_auth)).status_code == 302

    membership = await session.scalar(
        select(ChatMember).where(
            ChatMember.chat_id == uuid.UUID(chat_id), ChatMember.user_id == uuid.UUID(a_id)
        )
    )
    await session.delete(membership)
    await session.flush()

    response = await client.get(f"/api/attachments/{attachment_id}", headers=a_auth)

    assert response.status_code == 404


async def test_a_message_deleted_for_everyone_takes_its_file_out_of_reach(client, session):
    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    chat_id = (await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)).json()["id"]
    attachment_id = await _upload(client, a_auth)
    message = await _attach(session, attachment_id, chat_id, a_id)

    message.deleted_at = dt.datetime.now(dt.timezone.utc)
    await session.flush()

    response = await client.get(f"/api/attachments/{attachment_id}", headers=b_auth)

    assert response.status_code == 404


async def test_signing_in_is_required(client):
    _, headers = await signup(client)
    attachment_id = await _upload(client, headers)

    response = await client.get(f"/api/attachments/{attachment_id}")

    assert response.status_code == 401


async def test_an_id_that_never_existed_is_a_plain_404(client):
    _, headers = await signup(client)

    response = await client.get(f"/api/attachments/{uuid.uuid4()}", headers=headers)

    assert response.status_code == 404


async def test_a_guessed_id_cannot_tell_the_two_apart(client):
    _, mine = await signup(client)
    _, theirs = await signup(client)
    real = await _upload(client, mine)

    denied = await client.get(f"/api/attachments/{real}", headers=theirs)
    absent = await client.get(f"/api/attachments/{uuid.uuid4()}", headers=theirs)

    assert denied.status_code == absent.status_code == 404
    assert denied.json() == absent.json()


async def test_the_link_is_short_lived(client):
    _, headers = await signup(client)
    attachment_id = await _upload(client, headers)

    response = await client.get(f"/api/attachments/{attachment_id}", headers=headers)

    assert "expires=600" in response.headers["location"]


async def test_the_redirect_is_not_cached(client):
    _, headers = await signup(client)
    attachment_id = await _upload(client, headers)

    response = await client.get(f"/api/attachments/{attachment_id}", headers=headers)

    assert response.headers["cache-control"] == "no-store"


async def test_the_bytes_do_not_travel_through_us(client):
    _, headers = await signup(client)
    attachment_id = await _upload(client, headers)

    response = await client.get(f"/api/attachments/{attachment_id}", headers=headers)

    assert response.content == b""
    assert JPEG not in response.content


def test_the_link_lives_ten_minutes():
    from app.services import attachments as attachments_service

    assert attachments_service.SIGNED_URL_SECONDS == 600


async def test_a_document_keeps_its_name_all_the_way_to_the_disk(client, session):
    _, headers = await signup(client)
    uploaded = await client.post(
        "/api/attachments",
        content=b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n",
        headers={
            **headers,
            "content-type": "application/pdf",
            "x-file-name": quote("Звіт за квартал.pdf"),
        },
    )

    response = await client.get(f"/api/attachments/{uploaded.json()['id']}", headers=headers)

    disposition = unquote(response.headers["location"].split("disposition=")[1])
    assert disposition.startswith("attachment; filename*=UTF-8''")
    assert unquote(disposition.split("''")[1]) == "Звіт за квартал.pdf"


async def test_an_image_is_offered_in_place_not_as_a_download(client):
    _, headers = await signup(client)
    attachment_id = await _upload(client, headers)

    response = await client.get(f"/api/attachments/{attachment_id}", headers=headers)

    assert "disposition=inline" in response.headers["location"]


def test_the_disposition_is_part_of_what_is_signed():
    from app.services.storage.providers import sigv4

    plain = sigv4.presign_url(
        url="https://acct.r2.cloudflarestorage.com/b/att/x.pdf",
        expires_seconds=600,
        access_key="AKIAIOSFODNN7EXAMPLE",
        secret_key="wJalrXUtnFEMI/K7MDENG+bPxRfiCYEXAMPLEKEY",
        region="auto",
        now=dt.datetime(2026, 8, 21, 12, 34, 56, tzinfo=dt.timezone.utc),
    )
    with_header = sigv4.presign_url(
        url="https://acct.r2.cloudflarestorage.com/b/att/x.pdf",
        expires_seconds=600,
        access_key="AKIAIOSFODNN7EXAMPLE",
        secret_key="wJalrXUtnFEMI/K7MDENG+bPxRfiCYEXAMPLEKEY",
        region="auto",
        extra_params={"response-content-disposition": "attachment"},
        now=dt.datetime(2026, 8, 21, 12, 34, 56, tzinfo=dt.timezone.utc),
    )

    assert plain.split("X-Amz-Signature=")[1] != with_header.split("X-Amz-Signature=")[1]


async def test_fetching_is_guarded_against_a_runaway_loop(client, monkeypatch):
    from app.api import deps

    monkeypatch.setattr(deps, "ATTACHMENT_FETCH_MAX", 2)
    _, headers = await signup(client)
    attachment_id = await _upload(client, headers)

    codes = [
        (await client.get(f"/api/attachments/{attachment_id}", headers=headers)).status_code
        for _ in range(3)
    ]

    assert codes == [302, 302, 429]


def test_the_fetch_limit_is_not_tight_enough_to_break_scrolling():
    from app.api import deps

    assert deps.ATTACHMENT_FETCH_MAX >= 300


async def _upload_recording(client, headers) -> str:
    response = await client.post(
        "/api/attachments",
        content=tiny_m4a(),
        headers={
            **headers,
            "content-type": "audio/mp4",
            "x-file-name": quote("voice.m4a"),
            "x-audio-duration-ms": "23400",
        },
    )
    return response.json()["id"]


async def test_a_recording_is_offered_in_place_for_the_player(client):
    _, headers = await signup(client)
    attachment_id = await _upload_recording(client, headers)

    response = await client.get(f"/api/attachments/{attachment_id}", headers=headers)

    assert "disposition=inline" in response.headers["location"]


async def test_the_link_to_a_recording_is_never_cached(client):
    _, headers = await signup(client)
    attachment_id = await _upload_recording(client, headers)

    response = await client.get(f"/api/attachments/{attachment_id}", headers=headers)

    assert response.status_code == 302
    assert response.headers["cache-control"] == "no-store"


async def test_everyone_in_the_chat_can_fetch_a_recording(client, session):
    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    chat_id = (await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)).json()["id"]
    attachment_id = await _upload_recording(client, a_auth)
    await _attach(session, attachment_id, chat_id, a_id)

    response = await client.get(f"/api/attachments/{attachment_id}", headers=b_auth)

    assert response.status_code == 302


async def test_someone_outside_the_chat_cannot_fetch_a_recording(client, session):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    _, outsider = await signup(client)
    chat_id = (await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)).json()["id"]
    attachment_id = await _upload_recording(client, a_auth)
    await _attach(session, attachment_id, chat_id, a_id)

    response = await client.get(f"/api/attachments/{attachment_id}", headers=outsider)

    assert response.status_code == 404


async def test_an_unsent_recording_is_its_owners_alone(client):
    _, mine = await signup(client)
    _, theirs = await signup(client)
    attachment_id = await _upload_recording(client, mine)

    response = await client.get(f"/api/attachments/{attachment_id}", headers=theirs)

    assert response.status_code == 404


@pytest.mark.parametrize("upload", [_upload, _upload_recording], ids=["photo", "recording"])
async def test_a_message_hidden_for_oneself_takes_its_file_out_of_their_reach(
    client, session, upload
):
    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    chat_id = (await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)).json()["id"]
    attachment_id = await upload(client, a_auth)
    message = await _attach(session, attachment_id, chat_id, a_id)
    session.add(MessageDeletion(message_id=message.id, user_id=uuid.UUID(b_id)))
    await session.flush()

    hider = await client.get(f"/api/attachments/{attachment_id}", headers=b_auth)
    sender = await client.get(f"/api/attachments/{attachment_id}", headers=a_auth)

    assert hider.status_code == 404
    assert sender.status_code == 302


async def test_a_blocked_persons_recording_cannot_be_fetched_by_the_blocker(client, session):
    olena_id, olena = await signup(client, "Olena")
    pierre_id, pierre = await signup(client, "Pierre")
    chat_id = (await client.post("/api/chats", json={"user_id": pierre_id}, headers=olena)).json()["id"]
    assert (await client.post(f"/api/users/{pierre_id}/block", headers=olena)).status_code == 204
    attachment_id = await _upload_recording(client, pierre)
    await chat_service.send_message(
        session,
        await session.get(User, uuid.UUID(pierre_id)),
        uuid.UUID(chat_id),
        "",
        "uk",
        attachment_id=uuid.UUID(attachment_id),
    )
    await session.commit()

    blocker = await client.get(f"/api/attachments/{attachment_id}", headers=olena)
    author = await client.get(f"/api/attachments/{attachment_id}", headers=pierre)

    assert blocker.status_code == 404
    assert author.status_code == 302
