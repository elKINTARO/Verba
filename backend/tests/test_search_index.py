import pytest
from sqlalchemy import text

from app.models import Chat, ChatMember, Message, MessageTranslation, User

pytestmark = pytest.mark.asyncio


async def _seed(session):
    user = User(phone="+380000000019", display_name="Index", reading_language="uk")
    session.add(user)
    await session.flush()
    chat = Chat(type="direct")
    session.add(chat)
    await session.flush()
    session.add(ChatMember(chat_id=chat.id, user_id=user.id, role="member"))
    for i in range(20):
        message = Message(
            chat_id=chat.id,
            sender_id=user.id,
            source_lang="uk",
            original_text=f"рахунок номер {i} для оплати",
            style="auto",
        )
        session.add(message)
        await session.flush()
        session.add(
            MessageTranslation(
                message_id=message.id,
                target_lang="en",
                translated_text=f"invoice number {i} for payment",
                provider="test",
                model="test",
            )
        )
    await session.flush()


async def _plan(session, sql: str) -> str:
    await session.execute(text("SET LOCAL enable_seqscan = off"))
    rows = await session.execute(text(f"EXPLAIN {sql}"))
    return "\n".join(row[0] for row in rows)


async def test_an_infix_search_of_originals_reaches_for_the_trigram_index(session):
    await _seed(session)

    plan = await _plan(
        session, r"SELECT id FROM messages WHERE original_text ILIKE '%рахунок%' ESCAPE '\'"
    )

    assert "ix_messages_original_text_trgm" in plan, plan


async def test_an_infix_search_of_translations_reaches_for_it_too(session):
    await _seed(session)

    plan = await _plan(
        session,
        r"SELECT message_id FROM message_translations "
        r"WHERE translated_text ILIKE '%invoice%' ESCAPE '\'",
    )

    assert "ix_message_translations_text_trgm" in plan, plan


async def test_the_extension_the_indexes_are_built_on_is_installed(session):
    installed = await session.scalar(
        text("SELECT 1 FROM pg_extension WHERE extname = 'pg_trgm'")
    )

    assert installed == 1
