import uuid

import pytest
from sqlalchemy import select

from app.models import Attachment
from app.services.storage.factory import object_store

from conftest import signup, tiny_jpeg


async def _chat(client, auth, other_id) -> str:
    return (await client.post("/api/chats", json={"user_id": other_id}, headers=auth)).json()["id"]


async def _upload(client, auth) -> str:
    response = await client.post(
        "/api/attachments",
        content=tiny_jpeg(),
        headers={**auth, "content-type": "image/jpeg", "x-file-name": "photo.jpg"},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def _send(session, sender, chat_id: str, attachment_id: str, text: str = ""):
    from app.services import chat as chat_service

    message = await chat_service.send_message(
        session, sender, uuid.UUID(chat_id), text, "uk", None, uuid.UUID(attachment_id)
    )
    await session.commit()
    return message


async def _key_of(session, attachment_id: str) -> str:
    return await session.scalar(
        select(Attachment.storage_key).where(Attachment.id == uuid.UUID(attachment_id))
    )


async def _sender(session, user_id: str):
    from app.models import User

    return await session.get(User, uuid.UUID(user_id))


async def _translated(session, attachment_id: str, key: str) -> str:
    from app.models import DocumentTranslation
    from app.services.media import DOCX

    session.add(
        DocumentTranslation(
            attachment_id=uuid.UUID(attachment_id),
            target_lang="en",
            status="done",
            storage_key=key,
            file_name="contract.en.docx",
            content_type=DOCX,
            size_bytes=4096,
        )
    )
    await session.commit()
    await object_store().put(key, b"translated contract", DOCX)
    return key


async def test_deleting_a_message_for_everyone_erases_the_file(client, session):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = await _chat(client, a_auth, b_id)
    attachment_id = await _upload(client, a_auth)
    message = await _send(session, await _sender(session, a_id), chat_id, attachment_id)
    key = await _key_of(session, attachment_id)
    assert key in object_store().objects

    gone = await client.delete(
        f"/api/chats/{chat_id}/messages/{message.id}?scope=everyone", headers=a_auth
    )

    assert gone.status_code == 204
    assert key not in object_store().objects, "the bytes outlived the message"
    assert await _key_of(session, attachment_id) is None, "the row outlived the message"


async def test_deleting_a_message_for_myself_leaves_the_file_alone(client, session):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = await _chat(client, a_auth, b_id)
    attachment_id = await _upload(client, a_auth)
    message = await _send(session, await _sender(session, a_id), chat_id, attachment_id)
    key = await _key_of(session, attachment_id)

    gone = await client.delete(
        f"/api/chats/{chat_id}/messages/{message.id}?scope=me", headers=a_auth
    )

    assert gone.status_code == 204
    assert key in object_store().objects
    assert await _key_of(session, attachment_id) == key


async def test_deleting_a_whole_chat_erases_every_file_in_it(client, session):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = await _chat(client, a_auth, b_id)
    sender = await _sender(session, a_id)
    keys = []
    for _ in range(3):
        attachment_id = await _upload(client, a_auth)
        await _send(session, sender, chat_id, attachment_id)
        keys.append(await _key_of(session, attachment_id))
    assert all(key in object_store().objects for key in keys)

    gone = await client.delete(f"/api/chats/{chat_id}?scope=everyone", headers=a_auth)

    assert gone.status_code == 204
    assert not [key for key in keys if key in object_store().objects]


async def test_deleting_an_account_erases_what_was_sent_and_what_was_not(client, session):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = await _chat(client, a_auth, b_id)
    sender = await _sender(session, a_id)
    sent = await _upload(client, a_auth)
    await _send(session, sender, chat_id, sent)
    never_sent = await _upload(client, a_auth)
    sent_key = await _key_of(session, sent)
    unsent_key = await _key_of(session, never_sent)

    gone = await client.delete("/api/users/me", headers=a_auth)

    assert gone.status_code == 204
    assert sent_key not in object_store().objects, "a file they sent stayed in the bucket"
    assert unsent_key not in object_store().objects, "an abandoned upload stayed in the bucket"


async def test_someone_elses_files_survive_my_account_deletion(client, session):
    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    chat_id = await _chat(client, a_auth, b_id)
    theirs = await _upload(client, b_auth)
    await _send(session, await _sender(session, b_id), chat_id, theirs)
    their_key = await _key_of(session, theirs)

    await client.delete("/api/users/me", headers=a_auth)

    assert their_key in object_store().objects


async def test_a_store_that_refuses_does_not_undo_the_deletion(client, session, monkeypatch):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = await _chat(client, a_auth, b_id)
    attachment_id = await _upload(client, a_auth)
    message = await _send(session, await _sender(session, a_id), chat_id, attachment_id)

    async def refuse(keys):
        raise RuntimeError("the bucket is unreachable")

    monkeypatch.setattr(object_store(), "delete", refuse)

    gone = await client.delete(
        f"/api/chats/{chat_id}/messages/{message.id}?scope=everyone", headers=a_auth
    )

    assert gone.status_code == 204
    assert await _key_of(session, attachment_id) is None


async def test_a_failed_commit_leaves_both_the_message_and_its_file(client, session, monkeypatch):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = await _chat(client, a_auth, b_id)
    attachment_id = await _upload(client, a_auth)
    message = await _send(session, await _sender(session, a_id), chat_id, attachment_id)
    key = await _key_of(session, attachment_id)

    async def refuse_to_commit():
        raise RuntimeError("the database went away")

    monkeypatch.setattr(session, "commit", refuse_to_commit)

    with pytest.raises(RuntimeError):
        await client.delete(
            f"/api/chats/{chat_id}/messages/{message.id}?scope=everyone", headers=a_auth
        )

    assert key in object_store().objects, "the bytes were destroyed for a deletion that failed"
    await session.rollback()
    assert await _key_of(session, attachment_id) == key


async def _group(client, auth, member_ids) -> str:
    response = await client.post(
        "/api/chats/group", json={"user_ids": member_ids, "title": "Проєкт"}, headers=auth
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def test_the_last_person_out_of_a_group_takes_its_files_with_them(client, session):
    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    group = await _group(client, a_auth, [b_id])
    keys = []
    for user_id, auth in ((a_id, a_auth), (b_id, b_auth)):
        attachment_id = await _upload(client, auth)
        await _send(session, await _sender(session, user_id), group, attachment_id)
        keys.append(await _key_of(session, attachment_id))
    assert all(key in object_store().objects for key in keys)

    await client.delete(f"/api/chats/{group}/members/{a_id}", headers=a_auth)
    last_out = await client.delete(f"/api/chats/{group}/members/{b_id}", headers=b_auth)

    assert last_out.status_code == 204
    assert not [key for key in keys if key in object_store().objects]


async def test_someone_still_in_the_group_keeps_their_files(client, session):
    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    group = await _group(client, a_auth, [b_id])
    attachment_id = await _upload(client, b_auth)
    await _send(session, await _sender(session, b_id), group, attachment_id)
    key = await _key_of(session, attachment_id)

    await client.delete(f"/api/chats/{group}/members/{a_id}", headers=a_auth)

    assert key in object_store().objects, "leaving a room somebody is still in erased it"


async def test_sweeping_an_empty_room_erases_the_files_of_whoever_left_first(client, session):
    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    group = await _group(client, a_auth, [b_id])
    theirs = await _upload(client, b_auth)
    await _send(session, await _sender(session, b_id), group, theirs)
    key = await _key_of(session, theirs)

    await client.delete(f"/api/chats/{group}/members/{b_id}", headers=b_auth)
    gone = await client.delete("/api/users/me", headers=a_auth)

    assert gone.status_code == 204
    assert key not in object_store().objects


async def test_deleting_a_message_erases_the_translated_copies_of_its_file(client, session):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = await _chat(client, a_auth, b_id)
    attachment_id = await _upload(client, a_auth)
    message = await _send(session, await _sender(session, a_id), chat_id, attachment_id)
    translated = await _translated(session, attachment_id, "doc/one.en.docx")

    await client.delete(
        f"/api/chats/{chat_id}/messages/{message.id}?scope=everyone", headers=a_auth
    )

    assert translated not in object_store().objects, "the translation outlived the original"


async def test_deleting_a_chat_erases_the_translated_copies_too(client, session):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = await _chat(client, a_auth, b_id)
    attachment_id = await _upload(client, a_auth)
    await _send(session, await _sender(session, a_id), chat_id, attachment_id)
    translated = await _translated(session, attachment_id, "doc/two.en.docx")

    await client.delete(f"/api/chats/{chat_id}?scope=everyone", headers=a_auth)

    assert translated not in object_store().objects


async def test_deleting_an_account_erases_the_translated_copies_too(client, session):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = await _chat(client, a_auth, b_id)
    attachment_id = await _upload(client, a_auth)
    await _send(session, await _sender(session, a_id), chat_id, attachment_id)
    translated = await _translated(session, attachment_id, "doc/three.en.docx")

    gone = await client.delete("/api/users/me", headers=a_auth)

    assert gone.status_code == 204
    assert translated not in object_store().objects


async def test_a_translation_with_no_file_yet_is_never_sent_to_the_store(
    client, session, monkeypatch
):
    from app.models import DocumentTranslation

    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = await _chat(client, a_auth, b_id)
    attachment_id = await _upload(client, a_auth)
    message = await _send(session, await _sender(session, a_id), chat_id, attachment_id)
    session.add(
        DocumentTranslation(
            attachment_id=uuid.UUID(attachment_id), target_lang="en", status="pending"
        )
    )
    await session.commit()

    erased: list[str] = []
    erase = object_store().delete

    async def record(keys):
        erased.extend(keys)
        await erase(keys)

    monkeypatch.setattr(object_store(), "delete", record)

    await client.delete(
        f"/api/chats/{chat_id}/messages/{message.id}?scope=everyone", headers=a_auth
    )

    assert None not in erased


async def _paid_translation(session, attachment_id: str, key: str) -> uuid.UUID:
    from app.models import DocumentTranslation
    from app.services.media import DOCX

    row = DocumentTranslation(
        attachment_id=uuid.UUID(attachment_id),
        target_lang="en",
        status="done",
        storage_key=key,
        file_name="Звільнення Q3.en.docx",
        content_type=DOCX,
        size_bytes=4096,
        model="claude-sonnet-5",
        input_tokens=40_000,
        output_tokens=40_000,
    )
    session.add(row)
    await session.commit()
    await object_store().put(key, b"translated", DOCX)
    return row.id


async def _spend_of(session, row_id: uuid.UUID):
    from app.models import DocumentTranslation

    session.expire_all()
    return await session.get(DocumentTranslation, row_id)


async def test_deleting_a_message_keeps_what_its_translation_cost(client, session):
    from app.services import usage

    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = await _chat(client, a_auth, b_id)
    attachment_id = await _upload(client, a_auth)
    message = await _send(session, await _sender(session, a_id), chat_id, attachment_id)
    row_id = await _paid_translation(session, attachment_id, "doc/paid.en.docx")
    before = await usage.spent_today(session)

    await client.delete(
        f"/api/chats/{chat_id}/messages/{message.id}?scope=everyone", headers=a_auth
    )

    assert await usage.spent_today(session) == before, "deleting the message refunded the budget"
    kept = await _spend_of(session, row_id)
    assert (kept.input_tokens, kept.output_tokens) == (40_000, 40_000)


async def test_what_a_deleted_translation_cost_is_kept_without_the_file_it_named(client, session):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = await _chat(client, a_auth, b_id)
    attachment_id = await _upload(client, a_auth)
    message = await _send(session, await _sender(session, a_id), chat_id, attachment_id)
    row_id = await _paid_translation(session, attachment_id, "doc/named.en.docx")

    await client.delete(
        f"/api/chats/{chat_id}/messages/{message.id}?scope=everyone", headers=a_auth
    )

    kept = await _spend_of(session, row_id)
    assert kept.attachment_id is None
    assert (kept.storage_key, kept.file_name, kept.content_type, kept.size_bytes) == (
        None,
        None,
        None,
        None,
    ), "the name of a deleted file outlived the deletion"
    assert "doc/named.en.docx" not in object_store().objects


async def test_deleting_an_account_keeps_what_its_translations_cost(client, session):
    from app.services import usage

    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = await _chat(client, a_auth, b_id)
    attachment_id = await _upload(client, a_auth)
    await _send(session, await _sender(session, a_id), chat_id, attachment_id)
    row_id = await _paid_translation(session, attachment_id, "doc/account.en.docx")
    before = await usage.spent_today(session)

    await client.delete("/api/users/me", headers=a_auth)

    assert await usage.spent_today(session) == before
    kept = await _spend_of(session, row_id)
    assert kept.file_name is None
