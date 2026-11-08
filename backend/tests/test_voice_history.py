import uuid
from urllib.parse import quote

from sqlalchemy import event

from app.models import User, VoiceTranscript
from app.services import chat as chat_service

from conftest import tiny_m4a


async def _history(client, scene, who):
    response = await client.get(f"/api/chats/{scene['chat_id']}/messages", headers=scene[who])
    return response.json()["messages"]


async def _spoken(session, scene, **values):
    session.add(VoiceTranscript(attachment_id=scene["attachment_id"], **values))
    await session.commit()


async def test_a_reader_gets_the_words_with_the_recording(client, session, scene):
    await _spoken(session, scene, status="done", text="Привіт, як справи?", language="uk")

    [message] = await _history(client, scene, "reader")

    assert message["attachment"]["transcript"] == {
        "status": "done", "language": "uk", "text": "Привіт, як справи?", "failure": None
    }
    assert "storage_key" not in message["attachment"]


async def test_the_speaker_is_never_handed_their_own_words(client, session, scene):
    await _spoken(session, scene, status="done", text="Привіт", language="uk")

    [message] = await _history(client, scene, "sender")

    assert message["attachment"]["transcript"] is None


async def test_a_recording_nobody_asked_about_carries_nothing(client, scene):
    [message] = await _history(client, scene, "reader")

    assert message["attachment"]["transcript"] is None


async def test_the_state_of_an_unfinished_recognition_is_visible(client, session, scene):
    await _spoken(session, scene, status="failed", failure="transcription_unavailable")

    [message] = await _history(client, scene, "reader")

    assert message["attachment"]["transcript"] == {
        "status": "failed", "language": None, "text": None, "failure": "transcription_unavailable"
    }


async def test_a_deleted_message_gives_up_its_words_with_its_file(client, session, scene):
    await _spoken(session, scene, status="done", text="секрет", language="uk")
    response = await client.request(
        "DELETE",
        f"/api/chats/{scene['chat_id']}/messages/{scene['message_id']}",
        headers=scene["sender"],
        params={"scope": "everyone"},
    )
    assert response.status_code == 204

    messages = await _history(client, scene, "reader")

    assert all("секрет" not in str(m) for m in messages)


async def test_the_chat_list_shows_the_words_under_the_last_recording(client, session, scene):
    await _spoken(session, scene, status="done", text="Привіт", language="uk")

    chats = (await client.get("/api/chats", headers=scene["reader"])).json()

    assert chats[0]["last_message"]["attachment"]["transcript"]["text"] == "Привіт"


async def test_a_page_of_recordings_costs_one_lookup_for_their_words(client, session, scene):
    sender = await session.get(User, uuid.UUID(scene["sender_id"]))
    for extra in range(1, 12):
        uploaded = await client.post(
            "/api/attachments",
            content=tiny_m4a(2048 + extra),
            headers={
                **scene["sender"],
                "content-type": "audio/mp4",
                "x-file-name": quote("voice.m4a"),
                "x-audio-duration-ms": "5000",
            },
        )
        await chat_service.send_message(
            session, sender, uuid.UUID(scene["chat_id"]), "", "uk",
            attachment_id=uuid.UUID(uploaded.json()["id"]),
        )
    await session.commit()
    statements: list[str] = []

    def record(conn, cursor, statement, *_args):
        if "FROM voice_transcripts" in statement:
            statements.append(statement)

    engine = session.bind.sync_engine
    event.listen(engine, "before_cursor_execute", record)
    try:
        page = await _history(client, scene, "reader")
    finally:
        event.remove(engine, "before_cursor_execute", record)

    assert len(page) == 12
    assert len(statements) == 1, f"twelve recordings cost {len(statements)} queries"
