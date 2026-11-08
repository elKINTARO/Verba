import importlib.util
import uuid
from pathlib import Path

from sqlalchemy import func, select, text

from app.core.config import settings
from app.db.base import Base
from app.models import Chat, ChatMember, Message, MessageTranslation, User

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "purge-data.py"
_spec = importlib.util.spec_from_file_location("purge_data", _SCRIPT)
purge_data = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(purge_data)


async def _seed(session) -> None:
    author = User(display_name="Author", reading_language="uk", phone="+380990000001")
    reader = User(display_name="Reader", reading_language="en", phone="+380990000002")
    session.add_all([author, reader])
    await session.flush()

    chat = Chat(type="direct", direct_key=f"purge-{uuid.uuid4()}")
    session.add(chat)
    await session.flush()

    session.add_all(
        [
            ChatMember(chat_id=chat.id, user_id=author.id),
            ChatMember(chat_id=chat.id, user_id=reader.id),
        ]
    )
    first = Message(
        chat_id=chat.id, sender_id=author.id, source_lang="uk", original_text="Привіт"
    )
    session.add(first)
    await session.flush()

    session.add(
        Message(
            chat_id=chat.id,
            sender_id=reader.id,
            source_lang="en",
            original_text="Hello",
            reply_to_id=first.id,
        )
    )
    session.add(
        MessageTranslation(
            message_id=first.id,
            target_lang="en",
            translated_text="Hi",
            provider="mock",
            model="mock",
        )
    )
    await session.commit()


async def _total(session) -> int:
    total = 0
    for table in purge_data.TABLES:
        total += await session.scalar(select(func.count()).select_from(text(f'"{table}"')))
    return total


async def test_it_empties_every_table_and_keeps_the_migration(session):
    await _seed(session)
    assert await _total(session) > 0

    await session.rollback()

    assert await purge_data.run(settings.database_url, commit=True) == 0

    assert await _total(session) == 0
    assert await session.scalar(text("select version_num from alembic_version")) is not None


async def test_a_dry_run_deletes_nothing(session):
    await _seed(session)
    before = await _total(session)

    assert await purge_data.run(settings.database_url, commit=False) == 0

    assert await _total(session) == before


async def test_it_knows_about_every_table_the_migrations_created(session):
    conn = await session.connection()
    assert await purge_data.unknown_tables(conn) == []


def test_the_table_list_is_derived_from_the_models_not_written_by_hand():
    assert set(purge_data.TABLES) == {t.name for t in Base.metadata.sorted_tables}
    assert "alembic_version" not in purge_data.TABLES
