import uuid

import pytest
from sqlalchemy import select

from app.core.errors import BadRequestError
from app.models import Attachment, Chat, ChatMember, Message, User
from app.services import chat as chat_service


async def _user(session, name: str) -> User:
    user = User(display_name=name, reading_language="en")
    session.add(user)
    await session.flush()
    return user


async def _chat(session, *members: User) -> Chat:
    chat = Chat(type="direct")
    session.add(chat)
    await session.flush()
    session.add_all([ChatMember(chat_id=chat.id, user_id=m.id) for m in members])
    await session.flush()
    return chat


async def _upload(session, owner: User) -> Attachment:
    attachment = Attachment(
        owner_id=owner.id,
        kind="image",
        storage_key=f"att/{owner.id}/{uuid.uuid4().hex}.jpg",
        file_name="photo.jpg",
        content_type="image/jpeg",
        size_bytes=1234,
    )
    session.add(attachment)
    await session.flush()
    return attachment


async def _message_count(session, chat_id: uuid.UUID) -> int:
    return len(list(await session.scalars(select(Message.id).where(Message.chat_id == chat_id))))


async def test_a_photo_is_bound_to_the_message_that_carries_it(session):
    sender = await _user(session, "Sender")
    reader = await _user(session, "Reader")
    chat = await _chat(session, sender, reader)
    photo = await _upload(session, sender)

    message = await chat_service.send_message(
        session, sender, chat.id, "", "en", attachment_id=photo.id
    )

    await session.refresh(photo)
    assert photo.message_id == message.id


async def test_a_caption_and_a_photo_travel_together(session):
    sender = await _user(session, "Sender")
    chat = await _chat(session, sender, await _user(session, "Reader"))
    photo = await _upload(session, sender)

    message = await chat_service.send_message(
        session, sender, chat.id, "ось звіт", "en", attachment_id=photo.id
    )

    await session.refresh(photo)
    assert (message.original_text, photo.message_id) == ("ось звіт", message.id)


async def test_someone_elses_upload_cannot_be_stapled_to_my_message(session):
    sender = await _user(session, "Sender")
    stranger = await _user(session, "Stranger")
    chat = await _chat(session, sender, await _user(session, "Reader"))
    theirs = await _upload(session, stranger)
    await session.commit()

    with pytest.raises(BadRequestError):
        await chat_service.send_message(
            session, sender, chat.id, "look", "en", attachment_id=theirs.id
        )

    await session.rollback()
    await session.refresh(theirs)
    assert theirs.message_id is None


async def test_a_file_cannot_be_sent_twice(session):
    sender = await _user(session, "Sender")
    chat = await _chat(session, sender, await _user(session, "Reader"))
    photo = await _upload(session, sender)
    await session.commit()
    first = await chat_service.send_message(
        session, sender, chat.id, "", "en", attachment_id=photo.id
    )
    await session.commit()

    with pytest.raises(BadRequestError):
        await chat_service.send_message(
            session, sender, chat.id, "", "en", attachment_id=photo.id
        )

    first_id = first.id

    await session.rollback()
    await session.refresh(photo)
    assert photo.message_id == first_id, "the file moved to the second message"


async def test_an_attachment_that_never_existed_is_refused(session):
    sender = await _user(session, "Sender")
    chat = await _chat(session, sender, await _user(session, "Reader"))

    with pytest.raises(BadRequestError):
        await chat_service.send_message(
            session, sender, chat.id, "hi", "en", attachment_id=uuid.uuid4()
        )


async def test_a_refused_file_takes_the_message_with_it(session):
    sender = await _user(session, "Sender")
    chat = await _chat(session, sender, await _user(session, "Reader"))
    await session.commit()
    chat_id = chat.id

    with pytest.raises(BadRequestError):
        await chat_service.send_message(
            session, sender, chat_id, "", "en", attachment_id=uuid.uuid4()
        )
    await session.rollback()

    assert await _message_count(session, chat_id) == 0


async def test_all_three_refusals_say_the_same_thing(session):
    sender = await _user(session, "Sender")
    chat = await _chat(session, sender, await _user(session, "Reader"))
    stranger_file = await _upload(session, await _user(session, "Stranger"))
    used = await _upload(session, sender)
    await session.commit()
    await chat_service.send_message(session, sender, chat.id, "first", "en", attachment_id=used.id)
    await session.commit()
    chat_id, unknown = chat.id, uuid.uuid4()
    candidates = (unknown, stranger_file.id, used.id)

    said = set()
    for attachment_id in candidates:
        await session.refresh(sender)
        with pytest.raises(BadRequestError) as refused:
            await chat_service.send_message(
                session, sender, chat_id, "x", "en", attachment_id=attachment_id
            )
        await session.rollback()
        said.add(refused.value.message)

    assert len(said) == 1


async def test_a_message_with_no_file_is_untouched(session):
    sender = await _user(session, "Sender")
    chat = await _chat(session, sender, await _user(session, "Reader"))

    message = await chat_service.send_message(session, sender, chat.id, "просто текст", "en")

    assert message.original_text == "просто текст"
