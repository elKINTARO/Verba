import datetime as dt
import uuid

import pytest
from sqlalchemy import select

from app.core.errors import ForbiddenError, NotFoundError
from app.models import Chat, ChatMember, Message, MessageReaction, MessageTranslation, User
from app.services import chat as chat_service
from app.services.queue import TRANSLATION_QUEUE, is_translation_pending

pytestmark = pytest.mark.asyncio


async def _user(session, phone, lang):
    user = User(phone=phone, display_name=phone[-4:], reading_language=lang)
    session.add(user)
    await session.flush()
    return user


async def _chat(session, *users):
    chat = Chat(type="direct")
    session.add(chat)
    await session.flush()
    for user in users:
        session.add(ChatMember(chat_id=chat.id, user_id=user.id, role="member"))
    await session.flush()
    return chat


async def _message(session, chat, sender, text="перше", minutes_ago=0):
    message = Message(
        chat_id=chat.id,
        sender_id=sender.id,
        source_lang="uk",
        original_text=text,
        created_at=dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=minutes_ago),
    )
    session.add(message)
    await session.flush()
    return message


async def _translate(session, message, lang="en", text="first"):
    session.add(
        MessageTranslation(
            message_id=message.id,
            target_lang=lang,
            translated_text=text,
            provider="test",
            model="test",
        )
    )
    await session.flush()


async def _react(session, message, user, emoji="👍"):
    session.add(MessageReaction(message_id=message.id, user_id=user.id, emoji=emoji))
    await session.flush()


async def _reactions(session, message_id):
    rows = await session.scalars(
        select(MessageReaction).where(MessageReaction.message_id == message_id)
    )
    return list(rows)


async def _translations(session, message_id):
    rows = await session.scalars(
        select(MessageTranslation).where(MessageTranslation.message_id == message_id)
    )
    return list(rows)


async def _edit(session, chat, user, message, text, source_lang="uk"):
    return await chat_service.edit_message(
        session, chat.id, user.id, message.id, text, source_lang
    )


async def test_the_author_can_replace_their_own_words(session):
    author = await _user(session, "+380900000001", "uk")
    reader = await _user(session, "+380900000002", "en")
    chat = await _chat(session, author, reader)
    message = await _message(session, chat, author, "дедлан у птяницю")

    edited = await _edit(session, chat, author, message, "дедлайн у п'ятницю")

    assert edited.original_text == "дедлайн у п'ятницю"
    assert edited.edited_at is not None


async def test_nobody_else_can(session):
    author = await _user(session, "+380900000003", "uk")
    other = await _user(session, "+380900000004", "en")
    chat = await _chat(session, author, other)
    message = await _message(session, chat, author)

    with pytest.raises(ForbiddenError):
        await _edit(session, chat, other, message, "я цього не писав")


async def test_an_outsider_cannot_even_find_it(session):
    author = await _user(session, "+380900000005", "uk")
    reader = await _user(session, "+380900000006", "en")
    outsider = await _user(session, "+380900000007", "de")
    chat = await _chat(session, author, reader)
    message = await _message(session, chat, author)

    with pytest.raises(NotFoundError):
        await _edit(session, chat, outsider, message, "чуже")


async def test_a_message_from_another_chat_is_not_reachable_through_this_one(session):
    author = await _user(session, "+380900000008", "uk")
    reader = await _user(session, "+380900000009", "en")
    mine = await _chat(session, author, reader)
    theirs = await _chat(session, author, reader)
    elsewhere = await _message(session, theirs, author)

    with pytest.raises(NotFoundError):
        await _edit(session, mine, author, elsewhere, "підміна")


async def test_a_deleted_message_cannot_be_brought_back_by_editing_it(session):
    author = await _user(session, "+380900000010", "uk")
    reader = await _user(session, "+380900000011", "en")
    chat = await _chat(session, author, reader)
    message = await _message(session, chat, author)
    message.deleted_at = dt.datetime.now(dt.timezone.utc)
    message.original_text = ""
    await session.flush()

    with pytest.raises(NotFoundError):
        await _edit(session, chat, author, message, "знову тут")


async def test_the_window_closes(session):
    author = await _user(session, "+380900000012", "uk")
    reader = await _user(session, "+380900000013", "en")
    chat = await _chat(session, author, reader)
    old = await _message(session, chat, author, minutes_ago=16)

    with pytest.raises(ForbiddenError):
        await _edit(session, chat, author, old, "переписую вчорашнє")


async def test_just_inside_the_window_is_still_allowed(session):
    author = await _user(session, "+380900000014", "uk")
    reader = await _user(session, "+380900000015", "en")
    chat = await _chat(session, author, reader)
    recent = await _message(session, chat, author, minutes_ago=14)

    edited = await _edit(session, chat, author, recent, "встиг")

    assert edited.original_text == "встиг"


async def test_the_stale_translation_is_deleted_rather_than_left_to_be_overwritten(session):
    author = await _user(session, "+380900000016", "uk")
    reader = await _user(session, "+380900000017", "en")
    chat = await _chat(session, author, reader)
    message = await _message(session, chat, author, "зустріч о третій")
    await _translate(session, message, "en", "meeting at three")

    await _edit(session, chat, author, message, "зустріч о четвертій")

    assert await _translations(session, message.id) == []


async def test_reactions_do_not_survive_onto_the_new_text(session):
    author = await _user(session, "+380900000018", "uk")
    reader = await _user(session, "+380900000019", "en")
    chat = await _chat(session, author, reader)
    message = await _message(session, chat, author, "давай зробимо")
    await _react(session, message, reader)

    await _edit(session, chat, author, message, "давай не робимо")

    assert await _reactions(session, message.id) == []


async def test_the_edit_is_queued_for_translation(session):
    from app.core.redis import redis_client

    author = await _user(session, "+380900000020", "uk")
    reader = await _user(session, "+380900000021", "en")
    chat = await _chat(session, author, reader)
    message = await _message(session, chat, author)
    await redis_client.delete(TRANSLATION_QUEUE)

    await _edit(session, chat, author, message, "новий текст")

    queued = await redis_client.lrange(TRANSLATION_QUEUE, 0, -1)
    assert str(message.id) in queued
    assert await is_translation_pending(message.id) is True


async def test_saving_the_same_text_changes_nothing(session):
    author = await _user(session, "+380900000022", "uk")
    reader = await _user(session, "+380900000023", "en")
    chat = await _chat(session, author, reader)
    message = await _message(session, chat, author, "без змін")
    await _translate(session, message, "en", "unchanged")
    await _react(session, message, reader)

    edited = await _edit(session, chat, author, message, "без змін")

    assert edited.edited_at is None
    assert len(await _translations(session, message.id)) == 1
    assert len(await _reactions(session, message.id)) == 1


async def test_a_missing_message_is_not_found_rather_than_a_crash(session):
    author = await _user(session, "+380900000024", "uk")
    reader = await _user(session, "+380900000025", "en")
    chat = await _chat(session, author, reader)

    with pytest.raises(NotFoundError):
        await chat_service.edit_message(
            session, chat.id, author.id, uuid.uuid4(), "нічого", "uk"
        )


async def test_editing_into_another_language_re_points_the_translation(session):
    author = await _user(session, "+380900000026", "uk")
    reader = await _user(session, "+380900000027", "en")
    chat = await _chat(session, author, reader)
    message = await _message(session, chat, author, "привіт")

    edited = await _edit(session, chat, author, message, "hello there", source_lang="en")

    assert edited.source_lang == "en"
