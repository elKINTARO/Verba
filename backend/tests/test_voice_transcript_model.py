import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.models import Attachment, Chat, Message, User, VoiceTranscript


async def _scene(session):
    owner = User(display_name="Owner", reading_language="uk")
    session.add(owner)
    await session.flush()
    chat = Chat(type="direct")
    session.add(chat)
    await session.flush()
    message = Message(chat_id=chat.id, sender_id=owner.id, source_lang="uk", original_text="")
    session.add(message)
    await session.flush()
    attachment = Attachment(
        owner_id=owner.id,
        message_id=message.id,
        kind="audio",
        storage_key=f"att/{uuid.uuid4()}.m4a",
        file_name="voice.m4a",
        content_type="audio/mp4",
        size_bytes=48_000,
        duration_ms=23_400,
    )
    session.add(attachment)
    await session.flush()
    return owner, message, attachment


def _row(attachment, message, **kwargs) -> VoiceTranscript:
    return VoiceTranscript(attachment_id=attachment.id, **kwargs)


async def _of(session, attachment_id):
    return (
        await session.scalars(
            select(VoiceTranscript).where(VoiceTranscript.attachment_id == attachment_id)
        )
    ).all()


async def test_a_new_row_waits_with_nothing_filled_in(session):
    _, message, attachment = await _scene(session)
    row = _row(attachment, message)
    session.add(row)
    await session.flush()
    await session.refresh(row)

    assert row.status == "pending"
    assert (row.text, row.language, row.failure, row.model, row.audio_ms) == (
        None,
        None,
        None,
        None,
        None,
    )
    assert row.finished_at is None
    assert row.created_at is not None


async def test_a_recording_is_recognised_once_the_database_says_so(session):
    _, message, attachment = await _scene(session)
    session.add(_row(attachment, message))
    await session.flush()

    session.add(_row(attachment, message))
    with pytest.raises(IntegrityError):
        await session.flush()


@pytest.mark.parametrize("status", ["pending", "done", "empty", "failed"])
async def test_the_four_states_are_accepted(session, status):
    _, message, attachment = await _scene(session)
    session.add(_row(attachment, message, status=status))

    await session.flush()


async def test_any_other_state_is_refused(session):
    _, message, attachment = await _scene(session)
    session.add(_row(attachment, message, status="almost"))

    with pytest.raises((IntegrityError, DBAPIError)):
        await session.flush()


async def test_a_finished_row_keeps_what_was_said_and_what_it_cost(session):
    _, message, attachment = await _scene(session)
    row = _row(
        attachment,
        message,
        status="done",
        language="uk",
        text="Зустріч о чотирнадцятій",
        model="gpt-transcribe",
        audio_ms=23_400,
    )
    session.add(row)
    await session.flush()

    [stored] = await _of(session, attachment.id)
    assert (stored.text, stored.language, stored.model, stored.audio_ms) == (
        "Зустріч о чотирнадцятій",
        "uk",
        "gpt-transcribe",
        23_400,
    )


async def test_deleting_the_file_keeps_the_row_as_the_bill(session):
    _, message, attachment = await _scene(session)
    row = _row(attachment, message, status="done", audio_ms=23_400)
    session.add(row)
    await session.flush()
    row_id = row.id

    await session.delete(attachment)
    await session.flush()
    session.expire_all()

    kept = await session.get(VoiceTranscript, row_id)
    assert kept is not None
    assert kept.attachment_id is None
    assert kept.audio_ms == 23_400


async def test_deleting_the_message_with_its_file_keeps_the_row_too(session):
    _, message, attachment = await _scene(session)
    row = _row(attachment, message, status="done", audio_ms=1_000)
    session.add(row)
    await session.flush()
    row_id = row.id

    await session.delete(message)
    await session.flush()
    session.expire_all()

    kept = await session.get(VoiceTranscript, row_id)
    assert kept is not None
    assert kept.attachment_id is None
    assert kept.audio_ms == 1_000


async def test_rows_whose_file_is_gone_do_not_collide_with_each_other(session):
    await _scene(session)
    session.add(VoiceTranscript(attachment_id=None, status="done"))
    session.add(VoiceTranscript(attachment_id=None, status="done"))

    await session.flush()


async def test_a_row_cannot_point_at_a_file_that_never_existed(session):
    await _scene(session)
    session.add(VoiceTranscript(attachment_id=uuid.uuid4()))

    with pytest.raises(IntegrityError):
        await session.flush()
