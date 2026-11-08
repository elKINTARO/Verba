import datetime as dt
import uuid

from sqlalchemy import select

from app.models import Attachment, Chat, Message, User
from app.services.attachments import ORPHAN_MAX_AGE, reap_orphans
from app.services.storage.factory import object_store


async def _owner(session) -> User:
    user = User(display_name="Owner", reading_language="en")
    session.add(user)
    await session.flush()
    return user


async def _file(session, owner: User, *, age: dt.timedelta, message_id=None) -> Attachment:
    key = f"att/{owner.id}/{uuid.uuid4().hex}.jpg"
    await object_store().put(key, b"\xff\xd8\xff pretend", "image/jpeg")
    attachment = Attachment(
        owner_id=owner.id,
        message_id=message_id,
        kind="image",
        storage_key=key,
        file_name="photo.jpg",
        content_type="image/jpeg",
        size_bytes=9,
        created_at=dt.datetime.now(dt.UTC) - age,
    )
    session.add(attachment)
    await session.flush()
    return attachment


async def _message(session, sender: User) -> Message:
    chat = Chat(type="direct")
    session.add(chat)
    await session.flush()
    message = Message(chat_id=chat.id, sender_id=sender.id, source_lang="en", original_text="hi")
    session.add(message)
    await session.flush()
    return message


async def _row_exists(session, attachment_id: uuid.UUID) -> bool:
    return (
        await session.scalar(select(Attachment.id).where(Attachment.id == attachment_id))
    ) is not None


async def test_an_upload_that_never_became_a_message_is_removed_with_its_bytes(session):
    owner = await _owner(session)
    abandoned = await _file(session, owner, age=dt.timedelta(hours=25))
    key = abandoned.storage_key

    removed = await reap_orphans(session, object_store())

    assert removed == 1
    assert not await _row_exists(session, abandoned.id)
    assert key not in object_store().objects


async def test_an_upload_still_being_sent_is_left_alone(session):
    owner = await _owner(session)
    in_flight = await _file(session, owner, age=dt.timedelta(hours=23))

    await reap_orphans(session, object_store())

    assert await _row_exists(session, in_flight.id)
    assert in_flight.storage_key in object_store().objects


async def test_a_file_on_a_message_is_never_touched_however_old(session):
    owner = await _owner(session)
    message = await _message(session, owner)
    sent = await _file(session, owner, age=dt.timedelta(days=400), message_id=message.id)

    await reap_orphans(session, object_store())

    assert await _row_exists(session, sent.id)
    assert sent.storage_key in object_store().objects


async def test_nothing_to_reap_asks_the_store_for_nothing(session):
    class Loud:
        async def delete(self, keys):
            raise AssertionError("the store was asked to delete an empty list")

    assert await reap_orphans(session, Loud()) == 0


async def test_a_day_is_the_line(session):
    assert ORPHAN_MAX_AGE == dt.timedelta(hours=24)
    owner = await _owner(session)
    just_over = await _file(session, owner, age=ORPHAN_MAX_AGE + dt.timedelta(minutes=5))
    just_under = await _file(session, owner, age=ORPHAN_MAX_AGE - dt.timedelta(minutes=5))

    removed = await reap_orphans(session, object_store())

    assert removed == 1
    assert not await _row_exists(session, just_over.id)
    assert await _row_exists(session, just_under.id)
