import uuid

from sqlalchemy import select, update

from app.models import Chat, User, VoiceTranscript
from app.services import attachments as attachment_service
from app.services import chat as chat_service
from app.services import usage
from app.services.users import delete_account

WORDS = "це не має пережити видалення"


async def _recognised(session, scene):
    row = VoiceTranscript(
        attachment_id=scene["attachment_id"], status="done", text=WORDS, language="uk",
        model="gpt-transcribe", audio_ms=60_000,
    )
    session.add(row)
    await session.commit()
    scene["row_id"] = row.id


async def _all_rows(session, scene):
    session.expire_all()
    return list(await session.scalars(select(VoiceTranscript).where(VoiceTranscript.id == scene["row_id"])))


def _nothing_said_survives(rows):
    assert rows, "the row is the bill and has to stay"
    assert all(row.text is None and row.language is None for row in rows)


async def test_deleting_for_everyone_clears_the_words_and_keeps_the_bill(client, session, scene):
    await _recognised(session, scene)
    spent = await usage.voice_spent_today(session)

    response = await client.delete(
        f"/api/chats/{scene['chat_id']}/messages/{scene['message_id']}",
        params={"scope": "everyone"},
        headers=scene["sender"],
    )

    assert response.status_code == 204
    rows = await _all_rows(session, scene)
    _nothing_said_survives(rows)
    assert rows[0].audio_ms == 60_000 and rows[0].attachment_id is None
    assert await usage.voice_spent_today(session) == spent


async def test_deleting_for_oneself_leaves_the_words_for_everyone_else(client, session, scene):
    await _recognised(session, scene)

    await client.delete(
        f"/api/chats/{scene['chat_id']}/messages/{scene['message_id']}",
        params={"scope": "me"},
        headers=scene["reader"],
    )

    [row] = await _all_rows(session, scene)
    assert row.text == WORDS


async def test_deleting_the_chat_clears_the_words(session, scene):
    await _recognised(session, scene)

    await chat_service.delete_chats(session, [uuid.UUID(scene["chat_id"])])
    await session.commit()

    assert await session.get(Chat, uuid.UUID(scene["chat_id"])) is None
    _nothing_said_survives(await _all_rows(session, scene))


async def test_deleting_the_speakers_account_clears_the_words(session, scene):
    await _recognised(session, scene)

    await delete_account(session, await session.get(User, uuid.UUID(scene["sender_id"])))
    await session.commit()

    _nothing_said_survives(await _all_rows(session, scene))


async def test_the_sweep_clears_words_whose_recording_was_deleted_some_other_way(session, scene):
    await _recognised(session, scene)
    await session.execute(
        update(VoiceTranscript).where(VoiceTranscript.id == scene["row_id"]).values(attachment_id=None)
    )
    await session.commit()

    assert await attachment_service.clear_orphan_transcripts(session) >= 1

    _nothing_said_survives(await _all_rows(session, scene))
    assert await attachment_service.clear_orphan_transcripts(session) == 0
