import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.models import Attachment, DocumentTranslation, User
from app.services.media import DOCX

SHARED_KEY = "doc/one-object-two-rows.docx"
OUTPUT_KEY = "doc/contract.en.docx"


def _of(attachment: Attachment):
    """This attachment's translations, and nothing else in a shared table."""
    return select(DocumentTranslation).where(
        DocumentTranslation.attachment_id == attachment.id
    )


async def _owner(session, name: str = "Owner") -> User:
    user = User(display_name=name, reading_language="en")
    session.add(user)
    await session.flush()
    return user


async def _attachment(session, owner: User, key: str = "") -> Attachment:
    key = key or f"att/{uuid.uuid4()}.docx"
    attachment = Attachment(
        owner_id=owner.id,
        kind="file",
        storage_key=key,
        file_name="contract.docx",
        content_type=DOCX,
        size_bytes=40_000,
    )
    session.add(attachment)
    await session.flush()
    return attachment


def _pending(attachment: Attachment, target_lang: str = "en", **kwargs) -> DocumentTranslation:
    return DocumentTranslation(
        attachment_id=attachment.id,
        target_lang=target_lang,
        status=kwargs.pop("status", "pending"),
        **kwargs,
    )


async def test_a_pending_row_needs_nothing_but_the_file_and_the_language(session):
    attachment = await _attachment(session, await _owner(session))

    session.add(_pending(attachment))
    await session.flush()

    stored = await session.scalar(_of(attachment))
    assert stored.storage_key is None and stored.model is None


async def test_the_tokens_of_a_pending_row_start_at_zero(session):
    attachment = await _attachment(session, await _owner(session))

    session.add(_pending(attachment))
    await session.flush()

    stored = await session.scalar(_of(attachment))
    assert stored.input_tokens == 0 and stored.output_tokens == 0


async def test_a_second_press_for_the_same_language_is_refused_by_the_database(session):
    attachment = await _attachment(session, await _owner(session))
    session.add(_pending(attachment, "en"))
    await session.flush()

    session.add(_pending(attachment, "en"))
    with pytest.raises(IntegrityError):
        await session.flush()


async def test_the_same_file_can_be_translated_into_several_languages(session):
    attachment = await _attachment(session, await _owner(session))

    session.add_all([_pending(attachment, lang) for lang in ("en", "fr", "de")])
    await session.flush()

    rows = await session.scalars(
        select(DocumentTranslation).where(DocumentTranslation.attachment_id == attachment.id)
    )
    assert len(list(rows)) == 3


async def test_two_files_can_be_translated_into_the_same_language(session):
    owner = await _owner(session)
    first = await _attachment(session, owner)
    second = await _attachment(session, owner)

    session.add_all([_pending(first, "en"), _pending(second, "en")])
    await session.flush()

    rows = list(await session.scalars(_of(first))) + list(await session.scalars(_of(second)))
    assert len(rows) == 2


async def test_a_finished_row_carries_the_file_it_produced(session):
    attachment = await _attachment(session, await _owner(session))

    session.add(
        _pending(
            attachment,
            status="done",
            storage_key=OUTPUT_KEY,
            file_name="contract.en.docx",
            content_type=DOCX,
            size_bytes=41_000,
            model="fake-model",
            input_tokens=1200,
            output_tokens=1500,
        )
    )
    await session.flush()

    stored = await session.scalar(_of(attachment))
    assert stored.storage_key == OUTPUT_KEY and stored.size_bytes == 41_000


async def test_two_rows_may_not_point_at_one_stored_file(session):
    owner = await _owner(session)
    first = await _attachment(session, owner)
    second = await _attachment(session, owner)
    session.add(_pending(first, "en", status="done", storage_key=SHARED_KEY))
    await session.flush()

    session.add(_pending(second, "en", status="done", storage_key=SHARED_KEY))
    with pytest.raises(IntegrityError):
        await session.flush()


async def test_many_rows_may_wait_with_no_stored_file_at_all(session):
    owner = await _owner(session)
    attachments = [await _attachment(session, owner) for n in range(3)]

    session.add_all([_pending(attachment) for attachment in attachments])
    await session.flush()

    waiting = [
        row
        for attachment in attachments
        for row in await session.scalars(_of(attachment))
        if row.storage_key is None
    ]
    assert len(waiting) == 3


async def test_a_status_nobody_defined_is_refused(session):
    attachment = await _attachment(session, await _owner(session))

    session.add(_pending(attachment, status="halfway"))
    with pytest.raises((IntegrityError, DBAPIError)):
        await session.flush()


async def test_a_failed_row_still_carries_what_it_spent(session):
    attachment = await _attachment(session, await _owner(session))

    session.add(
        _pending(attachment, status="failed", model="fake-model", input_tokens=800, output_tokens=0)
    )
    await session.flush()

    stored = await session.scalar(_of(attachment))
    assert stored.input_tokens == 800 and stored.storage_key is None


async def test_deleting_the_file_takes_its_translations_with_it(session):
    attachment = await _attachment(session, await _owner(session))
    session.add(_pending(attachment))
    await session.flush()

    await session.delete(attachment)
    await session.flush()

    assert await session.scalar(_of(attachment)) is None


async def test_a_translation_of_a_file_that_does_not_exist_is_refused(session):
    session.add(
        DocumentTranslation(attachment_id=uuid.uuid4(), target_lang="en", status="pending")
    )

    with pytest.raises(IntegrityError):
        await session.flush()
