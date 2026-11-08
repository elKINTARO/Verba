import datetime as dt

import pytest
from sqlalchemy import select

from app.models import Chat, ChatMember, Message, User
from app.services import chat as chat_service

pytestmark = pytest.mark.asyncio


async def _user(session, phone):
    user = User(phone=phone, display_name=phone[-4:], reading_language="uk")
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


async def _message(session, chat, sender, created_at=None):
    message = Message(
        chat_id=chat.id, sender_id=sender.id, source_lang="uk", original_text="текст"
    )
    if created_at is not None:
        message.created_at = created_at
    session.add(message)
    await session.flush()
    return message


async def _set_read(session, chat, user, when):
    member = await session.scalar(
        select(ChatMember).where(
            ChatMember.chat_id == chat.id, ChatMember.user_id == user.id
        )
    )
    member.last_read_at = when
    await session.flush()


async def _item(session, chat, viewer):
    items = await chat_service.list_chats(session, viewer.id)
    return next(i for i in items if i["chat"].id == chat.id)


async def test_nobody_has_read_anything_until_somebody_opens_the_chat(session):
    a = await _user(session, "+380910000001")
    b = await _user(session, "+380910000002")
    chat = await _chat(session, a, b)
    await _message(session, chat, a)

    assert (await _item(session, chat, a))["others_read_at"] is None


async def test_the_senders_view_moves_once_the_other_person_reads(session):
    a = await _user(session, "+380910000003")
    b = await _user(session, "+380910000004")
    chat = await _chat(session, a, b)
    await _message(session, chat, a)

    await chat_service.mark_read(session, chat.id, b.id)

    assert (await _item(session, chat, a))["others_read_at"] is not None


async def test_reading_your_own_chat_tells_you_nothing_about_the_other_person(session):
    a = await _user(session, "+380910000005")
    b = await _user(session, "+380910000006")
    chat = await _chat(session, a, b)
    await _message(session, chat, a)

    await chat_service.mark_read(session, chat.id, a.id)

    assert (await _item(session, chat, a))["others_read_at"] is None


async def test_the_returned_time_is_the_one_that_was_stored(session):
    from sqlalchemy import select

    a = await _user(session, "+380910000007")
    b = await _user(session, "+380910000008")
    chat = await _chat(session, a, b)

    read_at = await chat_service.mark_read(session, chat.id, b.id)

    stored = await session.scalar(
        select(ChatMember.last_read_at).where(
            ChatMember.chat_id == chat.id, ChatMember.user_id == b.id
        )
    )
    assert read_at == stored
    assert read_at.tzinfo is not None


async def test_a_message_sent_after_the_read_is_not_covered_by_it(session):
    a = await _user(session, "+380910000009")
    b = await _user(session, "+380910000010")
    chat = await _chat(session, a, b)
    read_at = await chat_service.mark_read(session, chat.id, b.id)

    later = await _message(session, chat, a, created_at=read_at + dt.timedelta(seconds=1))

    assert later.created_at > read_at


async def test_a_message_sent_before_the_read_is_covered_by_it(session):
    a = await _user(session, "+380910000026")
    b = await _user(session, "+380910000027")
    chat = await _chat(session, a, b)
    read_at = await chat_service.mark_read(session, chat.id, b.id)

    earlier = await _message(session, chat, a, created_at=read_at - dt.timedelta(seconds=1))

    assert earlier.created_at <= read_at


async def test_in_a_group_it_waits_for_the_slowest_reader(session):
    a = await _user(session, "+380910000011")
    b = await _user(session, "+380910000012")
    c = await _user(session, "+380910000013")
    chat = Chat(type="group")
    session.add(chat)
    await session.flush()
    for user in (a, b, c):
        session.add(ChatMember(chat_id=chat.id, user_id=user.id, role="member"))
    await session.flush()
    await _message(session, chat, a)

    await chat_service.mark_read(session, chat.id, b.id)

    assert (await _item(session, chat, a))["others_read_at"] is None, "c has not read it"

    await chat_service.mark_read(session, chat.id, c.id)

    assert (await _item(session, chat, a))["others_read_at"] is not None


async def test_it_reports_the_earliest_of_them_not_the_latest(session):
    a = await _user(session, "+380910000014")
    b = await _user(session, "+380910000015")
    c = await _user(session, "+380910000016")
    chat = Chat(type="group")
    session.add(chat)
    await session.flush()
    for user in (a, b, c):
        session.add(ChatMember(chat_id=chat.id, user_id=user.id, role="member"))
    await session.flush()

    base = dt.datetime(2026, 8, 6, 10, 0, tzinfo=dt.timezone.utc)
    await _set_read(session, chat, b, base)
    await _set_read(session, chat, c, base + dt.timedelta(minutes=5))

    assert (await _item(session, chat, a))["others_read_at"] == base


async def test_the_timestamp_shares_a_clock_with_the_messages_it_is_compared_to(session):
    a = await _user(session, "+380910000017")
    b = await _user(session, "+380910000018")
    chat = await _chat(session, a, b)

    same_transaction = await _message(session, chat, a)
    read_at = await chat_service.mark_read(session, chat.id, b.id)

    assert read_at == same_transaction.created_at
    assert read_at.tzinfo is not None


async def test_marking_read_again_never_moves_the_line_backwards(session):
    a = await _user(session, "+380910000019")
    b = await _user(session, "+380910000020")
    chat = await _chat(session, a, b)

    first = await chat_service.mark_read(session, chat.id, b.id)
    second = await chat_service.mark_read(session, chat.id, b.id)

    assert second >= first


async def test_an_outsider_cannot_mark_a_chat_read(session):
    from app.core.errors import NotFoundError

    a = await _user(session, "+380910000021")
    b = await _user(session, "+380910000022")
    outsider = await _user(session, "+380910000023")
    chat = await _chat(session, a, b)

    with pytest.raises(NotFoundError):
        await chat_service.mark_read(session, chat.id, outsider.id)


async def test_a_never_opened_chat_reports_none_rather_than_the_epoch(session):
    a = await _user(session, "+380910000024")
    b = await _user(session, "+380910000025")
    chat = await _chat(session, a, b)

    item = await _item(session, chat, a)

    assert item["others_read_at"] is None
    assert not isinstance(item["others_read_at"], dt.datetime)
