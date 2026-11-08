import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.models import Attachment, Chat, Message, User


async def _user(session, name: str = "Owner") -> User:
    user = User(display_name=name, reading_language="en")
    session.add(user)
    await session.flush()
    return user


async def _message(session, sender: User) -> Message:
    chat = Chat(type="direct")
    session.add(chat)
    await session.flush()
    message = Message(
        chat_id=chat.id, sender_id=sender.id, source_lang="en", original_text="here you go"
    )
    session.add(message)
    await session.flush()
    return message


async def _still_there(session, attachment_id) -> uuid.UUID | None:
    return await session.scalar(select(Attachment.id).where(Attachment.id == attachment_id))


def _file(owner: User, key: str, **kwargs) -> Attachment:
    return Attachment(
        owner_id=owner.id,
        kind=kwargs.pop("kind", "image"),
        storage_key=key,
        file_name="photo.jpg",
        content_type="image/jpeg",
        size_bytes=1234,
        **kwargs,
    )


async def test_many_files_can_wait_unattached_at_once(session):
    owner = await _user(session)
    session.add_all([_file(owner, f"att/{owner.id}/{i}.jpg") for i in range(3)])
    await session.flush()

    waiting = await session.scalars(
        select(Attachment).where(Attachment.owner_id == owner.id, Attachment.message_id.is_(None))
    )
    assert len(list(waiting)) == 3


async def test_a_message_carries_at_most_one_file(session):
    owner = await _user(session)
    message = await _message(session, owner)
    session.add(_file(owner, "att/one.jpg", message_id=message.id))
    await session.flush()

    session.add(_file(owner, "att/two.jpg", message_id=message.id))
    with pytest.raises(IntegrityError):
        await session.flush()


async def test_two_rows_cannot_claim_the_same_object(session):
    owner = await _user(session)
    session.add(_file(owner, "att/same.jpg"))
    await session.flush()

    session.add(_file(owner, "att/same.jpg"))
    with pytest.raises(IntegrityError):
        await session.flush()


async def test_a_file_is_an_image_or_a_file_and_nothing_else(session):
    owner = await _user(session)
    session.add(_file(owner, "att/odd.bin", kind="video"))

    with pytest.raises((IntegrityError, DBAPIError)):
        await session.flush()


def _voice(owner: User, key: str, **kwargs) -> Attachment:
    return Attachment(
        owner_id=owner.id,
        kind="audio",
        storage_key=key,
        file_name="voice.m4a",
        content_type="audio/mp4",
        size_bytes=48_000,
        **kwargs,
    )


async def test_a_voice_recording_keeps_its_length(session):
    owner = await _user(session)
    voice = _voice(owner, "att/voice.m4a", duration_ms=23_400)
    session.add(voice)
    await session.flush()

    assert await session.scalar(
        select(Attachment.duration_ms).where(Attachment.id == voice.id)
    ) == 23_400


async def test_a_voice_recording_without_a_length_is_refused(session):
    owner = await _user(session)
    session.add(_voice(owner, "att/mute.m4a"))

    with pytest.raises((IntegrityError, DBAPIError)):
        await session.flush()


async def test_a_photo_needs_no_length(session):
    owner = await _user(session)
    photo = _file(owner, "att/photo.jpg")
    session.add(photo)
    await session.flush()

    assert await session.scalar(
        select(Attachment.duration_ms).where(Attachment.id == photo.id)
    ) is None


async def test_deleting_the_message_takes_the_row_with_it(session):
    owner = await _user(session)
    message = await _message(session, owner)
    attached = _file(owner, "att/gone.jpg", message_id=message.id)
    session.add(attached)
    await session.flush()
    attachment_id = attached.id

    await session.delete(message)
    await session.flush()

    assert await _still_there(session, attachment_id) is None


async def test_deleting_the_owner_takes_their_unsent_files_with_them(session):
    owner = await _user(session)
    waiting = _file(owner, "att/orphan.jpg")
    session.add(waiting)
    await session.flush()
    attachment_id = waiting.id

    await session.delete(owner)
    await session.flush()

    assert await _still_there(session, attachment_id) is None


async def test_a_file_cannot_belong_to_a_message_that_does_not_exist(session):
    owner = await _user(session)
    session.add(_file(owner, "att/nowhere.jpg", message_id=uuid.uuid4()))

    with pytest.raises(IntegrityError):
        await session.flush()
