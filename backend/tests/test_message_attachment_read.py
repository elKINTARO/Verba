import uuid

from sqlalchemy import event, select

from app.models import Attachment, DocumentTranslation, Message

from conftest import signup


async def _chat_between(client, a_auth, b_id) -> str:
    return (await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)).json()["id"]


async def _message_with_a_file(session, chat_id, sender_id, text="") -> Message:
    message = Message(
        chat_id=uuid.UUID(chat_id),
        sender_id=uuid.UUID(sender_id),
        source_lang="uk",
        original_text=text,
    )
    session.add(message)
    await session.flush()
    session.add(
        Attachment(
            owner_id=uuid.UUID(sender_id),
            message_id=message.id,
            kind="image",
            storage_key=f"att/{sender_id}/{uuid.uuid4().hex}.jpg",
            file_name="звіт.jpg",
            content_type="image/jpeg",
            size_bytes=2048,
            width=800,
            height=600,
        )
    )
    await session.flush()
    return message


async def test_history_carries_the_file(client, session):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = await _chat_between(client, a_auth, b_id)
    await _message_with_a_file(session, chat_id, a_id)

    rows = (await client.get(f"/api/chats/{chat_id}/messages", headers=a_auth)).json()["messages"]

    attachment = rows[0]["attachment"]
    assert attachment["file_name"] == "звіт.jpg"
    assert attachment["kind"] == "image"
    assert (attachment["width"], attachment["height"]) == (800, 600)
    assert attachment["size_bytes"] == 2048


async def test_the_key_is_not_in_the_history_either(client, session):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = await _chat_between(client, a_auth, b_id)
    await _message_with_a_file(session, chat_id, a_id)

    rows = (await client.get(f"/api/chats/{chat_id}/messages", headers=a_auth)).json()["messages"]

    assert "storage_key" not in rows[0]["attachment"]


async def test_a_message_without_a_file_says_so(client, session):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = await _chat_between(client, a_auth, b_id)
    message = Message(
        chat_id=uuid.UUID(chat_id),
        sender_id=uuid.UUID(a_id),
        source_lang="uk",
        original_text="просто текст",
    )
    session.add(message)
    await session.flush()

    rows = (await client.get(f"/api/chats/{chat_id}/messages", headers=a_auth)).json()["messages"]

    assert rows[0]["attachment"] is None


async def test_a_page_of_photos_costs_what_a_single_one_costs(client, session):
    a_id, a_auth = await signup(client)
    many_chat = await _chat_between(client, a_auth, (await signup(client))[0])
    for _ in range(20):
        await _message_with_a_file(session, many_chat, a_id)

    statements: list[str] = []

    def record(conn, cursor, statement, *_args):
        if "FROM attachments" in statement:
            statements.append(statement)

    engine = session.bind.sync_engine
    event.listen(engine, "before_cursor_execute", record)
    try:
        page = await client.get(f"/api/chats/{many_chat}/messages", headers=a_auth)
    finally:
        event.remove(engine, "before_cursor_execute", record)

    assert len(page.json()["messages"]) == 20
    assert all(row["attachment"] is not None for row in page.json()["messages"])
    assert len(statements) == 1, f"twenty photos cost {len(statements)} queries"


async def test_editing_a_caption_does_not_lose_the_photo(client, session):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = await _chat_between(client, a_auth, b_id)
    message = await _message_with_a_file(session, chat_id, a_id, text="старий підпис")
    await session.commit()

    edited = await client.patch(
        f"/api/chats/{chat_id}/messages/{message.id}",
        json={"text": "новий підпис"},
        headers=a_auth,
    )

    assert edited.status_code == 200
    assert edited.json()["attachment"]["file_name"] == "звіт.jpg"


async def test_deleting_for_everyone_takes_the_file_name_with_it(client, session):
    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    chat_id = await _chat_between(client, a_auth, b_id)
    message = await _message_with_a_file(session, chat_id, a_id, text="дивись")
    await session.commit()

    gone = await client.delete(
        f"/api/chats/{chat_id}/messages/{message.id}?scope=everyone", headers=a_auth
    )

    assert gone.status_code == 204
    rows = (await client.get(f"/api/chats/{chat_id}/messages", headers=b_auth)).json()["messages"]
    assert rows[0]["deleted_at"] is not None
    assert rows[0]["attachment"] is None, "the file name outlived the message"


async def test_the_chat_list_can_tell_a_photo_from_a_blank_message(client, session):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = await _chat_between(client, a_auth, b_id)
    await _message_with_a_file(session, chat_id, a_id)
    await session.commit()

    chats = (await client.get("/api/chats", headers=a_auth)).json()

    preview = [c for c in chats if c["id"] == chat_id][0]["last_message"]
    assert preview["original_text"] == ""
    assert preview["attachment"]["kind"] == "image"
    assert preview["attachment"]["file_name"] == "звіт.jpg"


async def test_a_plain_last_message_carries_no_file(client, session):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = await _chat_between(client, a_auth, b_id)
    session.add(
        Message(
            chat_id=uuid.UUID(chat_id),
            sender_id=uuid.UUID(a_id),
            source_lang="uk",
            original_text="звичайне",
        )
    )
    await session.commit()

    chats = (await client.get("/api/chats", headers=a_auth)).json()

    preview = [c for c in chats if c["id"] == chat_id][0]["last_message"]
    assert preview["attachment"] is None


async def test_the_whole_chat_list_costs_one_lookup_however_many_chats(client, session):
    a_id, a_auth = await signup(client)
    for _ in range(10):
        chat_id = await _chat_between(client, a_auth, (await signup(client))[0])
        await _message_with_a_file(session, chat_id, a_id)
    await session.commit()

    statements: list[str] = []

    def record(conn, cursor, statement, *_args):
        if "FROM attachments" in statement:
            statements.append(statement)

    engine = session.bind.sync_engine
    event.listen(engine, "before_cursor_execute", record)
    try:
        listed = await client.get("/api/chats", headers=a_auth)
    finally:
        event.remove(engine, "before_cursor_execute", record)

    assert len(listed.json()) == 10
    assert all(c["last_message"]["attachment"] is not None for c in listed.json())
    assert len(statements) == 1, f"ten chats cost {len(statements)} queries"


async def test_a_caption_can_be_taken_off_a_photo(client, session):
    from app.core.redis import redis_client
    from app.services.queue import TRANSLATION_QUEUE

    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = await _chat_between(client, a_auth, b_id)
    message = await _message_with_a_file(session, chat_id, a_id, text="хибний підпис")
    await session.commit()
    await redis_client.delete(TRANSLATION_QUEUE)

    cleared = await client.patch(
        f"/api/chats/{chat_id}/messages/{message.id}", json={"text": ""}, headers=a_auth
    )

    assert cleared.status_code == 200
    assert cleared.json()["original_text"] == ""
    assert cleared.json()["attachment"]["file_name"] == "звіт.jpg"
    assert cleared.json()["translation_pending"] is False, "a spinner over a picture forever"
    assert await redis_client.lrange(TRANSLATION_QUEUE, 0, -1) == []
    await redis_client.delete(TRANSLATION_QUEUE)


async def test_a_message_with_no_file_still_cannot_be_emptied(client, session):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = await _chat_between(client, a_auth, b_id)
    message = Message(
        chat_id=uuid.UUID(chat_id),
        sender_id=uuid.UUID(a_id),
        source_lang="uk",
        original_text="самі слова",
    )
    session.add(message)
    await session.commit()

    emptied = await client.patch(
        f"/api/chats/{chat_id}/messages/{message.id}", json={"text": "   "}, headers=a_auth
    )

    assert emptied.status_code == 400
    rows = (await client.get(f"/api/chats/{chat_id}/messages", headers=a_auth)).json()["messages"]
    assert rows[0]["original_text"] == "самі слова"


DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


async def _message_with_a_document(session, chat_id, sender_id) -> Message:
    message = Message(
        chat_id=uuid.UUID(chat_id),
        sender_id=uuid.UUID(sender_id),
        source_lang="uk",
        original_text="",
    )
    session.add(message)
    await session.flush()
    session.add(
        Attachment(
            owner_id=uuid.UUID(sender_id),
            message_id=message.id,
            kind="file",
            storage_key=f"att/{sender_id}/{uuid.uuid4().hex}.docx",
            file_name="Договір.docx",
            content_type=DOCX,
            size_bytes=4096,
        )
    )
    await session.flush()
    return message


async def _ordered(session, message_id, target_lang, status="pending") -> DocumentTranslation:
    attachment = await session.scalar(
        select(Attachment).where(Attachment.message_id == message_id)
    )
    row = DocumentTranslation(
        attachment_id=attachment.id, target_lang=target_lang, status=status
    )
    session.add(row)
    await session.flush()
    return row


def _watching(session, table: str):
    statements: list[str] = []

    def record(conn, cursor, statement, *_args):
        if f"FROM {table}" in statement:
            statements.append(statement)

    return statements, record


async def test_a_document_nobody_ordered_carries_no_translation(client, session):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = await _chat_between(client, a_auth, b_id)
    await _message_with_a_document(session, chat_id, a_id)

    rows = (await client.get(f"/api/chats/{chat_id}/messages", headers=a_auth)).json()["messages"]

    assert rows[0]["attachment"]["translation"] is None


async def test_the_history_says_where_the_translation_has_got_to(client, session):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = await _chat_between(client, a_auth, b_id)
    await client.patch("/api/users/me", json={"reading_language": "fr"}, headers=a_auth)
    message = await _message_with_a_document(session, chat_id, a_id)
    await _ordered(session, message.id, "fr", status="done")

    rows = (await client.get(f"/api/chats/{chat_id}/messages", headers=a_auth)).json()["messages"]

    assert rows[0]["attachment"]["translation"] == {
        "status": "done",
        "target_lang": "fr",
        "file_name": None,
        "content_type": None,
        "failure": None,
    }


async def test_each_reader_is_told_about_their_own_language_only(client, session):
    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    await client.patch("/api/users/me", json={"reading_language": "fr"}, headers=a_auth)
    await client.patch("/api/users/me", json={"reading_language": "de"}, headers=b_auth)
    chat_id = await _chat_between(client, a_auth, b_id)
    message = await _message_with_a_document(session, chat_id, a_id)
    await _ordered(session, message.id, "fr", status="done")

    for_a = (await client.get(f"/api/chats/{chat_id}/messages", headers=a_auth)).json()["messages"]
    for_b = (await client.get(f"/api/chats/{chat_id}/messages", headers=b_auth)).json()["messages"]

    assert for_a[0]["attachment"]["translation"]["target_lang"] == "fr"
    assert for_b[0]["attachment"]["translation"] is None, "B was told what A reads"


async def test_a_page_of_documents_costs_one_lookup_for_their_translations(client, session):
    a_id, a_auth = await signup(client)
    chat_id = await _chat_between(client, a_auth, (await signup(client))[0])
    for _ in range(20):
        message = await _message_with_a_document(session, chat_id, a_id)
        await _ordered(session, message.id, "en", status="done")

    statements, record = _watching(session, "document_translations")
    engine = session.bind.sync_engine
    event.listen(engine, "before_cursor_execute", record)
    try:
        page = await client.get(f"/api/chats/{chat_id}/messages", headers=a_auth)
    finally:
        event.remove(engine, "before_cursor_execute", record)

    rows = page.json()["messages"]
    assert len(rows) == 20
    assert all(r["attachment"]["translation"]["status"] == "done" for r in rows)
    assert len(statements) == 1, f"twenty documents cost {len(statements)} queries"


async def test_the_chat_list_costs_one_lookup_for_translations_too(client, session):
    a_id, a_auth = await signup(client)
    for _ in range(10):
        chat_id = await _chat_between(client, a_auth, (await signup(client))[0])
        message = await _message_with_a_document(session, chat_id, a_id)
        await _ordered(session, message.id, "en", status="done")
    await session.commit()

    statements, record = _watching(session, "document_translations")
    engine = session.bind.sync_engine
    event.listen(engine, "before_cursor_execute", record)
    try:
        listed = await client.get("/api/chats", headers=a_auth)
    finally:
        event.remove(engine, "before_cursor_execute", record)

    assert len(listed.json()) == 10
    assert all(
        c["last_message"]["attachment"]["translation"]["status"] == "done" for c in listed.json()
    )
    assert len(statements) == 1, f"ten chats cost {len(statements)} queries"


async def test_a_chat_with_no_documents_asks_nothing_about_translations(client, session):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = await _chat_between(client, a_auth, b_id)
    await _message_with_a_file(session, chat_id, a_id)

    statements, record = _watching(session, "document_translations")
    engine = session.bind.sync_engine
    event.listen(engine, "before_cursor_execute", record)
    try:
        await client.get(f"/api/chats/{chat_id}/messages", headers=a_auth)
    finally:
        event.remove(engine, "before_cursor_execute", record)

    assert statements == []


async def test_editing_a_caption_keeps_the_translation_on_the_file(client, session):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = await _chat_between(client, a_auth, b_id)
    await client.patch("/api/users/me", json={"reading_language": "pl"}, headers=a_auth)
    message = await _message_with_a_document(session, chat_id, a_id)
    message.original_text = "старий підпис"
    await _ordered(session, message.id, "pl", status="done")
    await session.commit()

    edited = await client.patch(
        f"/api/chats/{chat_id}/messages/{message.id}", json={"text": "новий"}, headers=a_auth
    )

    assert edited.json()["attachment"]["translation"] == {
        "status": "done",
        "target_lang": "pl",
        "file_name": None,
        "content_type": None,
        "failure": None,
    }


async def test_a_finished_translation_says_what_the_file_is_called(client, session):
    a_id, a_auth = await signup(client)
    b_id, _ = await signup(client)
    chat_id = await _chat_between(client, a_auth, b_id)
    await client.patch("/api/users/me", json={"reading_language": "en"}, headers=a_auth)
    message = await _message_with_a_document(session, chat_id, a_id)
    row = await _ordered(session, message.id, "en", status="done")
    row.file_name = "Договір.en.docx"
    row.content_type = DOCX
    await session.commit()

    rows = (await client.get(f"/api/chats/{chat_id}/messages", headers=a_auth)).json()["messages"]

    assert rows[0]["attachment"]["translation"] == {
        "status": "done",
        "target_lang": "en",
        "file_name": "Договір.en.docx",
        "content_type": DOCX,
        "failure": None,
    }
