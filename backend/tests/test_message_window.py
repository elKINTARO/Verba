import datetime as dt
import uuid

import pytest

from app.models import Chat, ChatMember, MessageDeletion, User
from app.services.chat import list_messages, send_message

TOTAL = 40
PAGE = 10


async def _user(session, phone, name):
    user = User(phone=phone, display_name=name, reading_language="uk")
    session.add(user)
    await session.flush()
    return user


@pytest.fixture
async def thread(session):
    olena = await _user(session, "+380670000501", "Olena")
    pierre = await _user(session, "+380670000502", "Pierre")
    chat = Chat(type="direct")
    session.add(chat)
    await session.flush()
    for user in (olena, pierre):
        session.add(ChatMember(chat_id=chat.id, user_id=user.id, role="member"))
    await session.flush()

    start = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=2)
    messages = []
    for i in range(TOTAL):
        m = await send_message(session, olena, chat.id, f"повідомлення {i:02d}", "uk")
        m.created_at = start + dt.timedelta(minutes=i)
        messages.append(m)
    await session.flush()
    return dict(olena=olena, pierre=pierre, chat=chat, messages=messages)


async def _window(session, thread, **kwargs):
    items, _events, next_cursor, prev_cursor = await list_messages(
        session, thread["chat"].id, thread["olena"].id, "uk", limit=PAGE, **kwargs
    )
    return [m.original_text for m, _t, _p in items], next_cursor, prev_cursor


async def test_without_an_anchor_the_newest_messages_come_first(session, thread):
    texts, next_cursor, prev_cursor = await _window(session, thread)

    assert texts[0] == "повідомлення 39"
    assert next_cursor is not None, "there is older history to walk into"
    assert prev_cursor is None, "we are already at the newest end"


async def test_an_anchor_brings_back_a_message_no_paging_would_reach(session, thread):
    old = thread["messages"][5]

    texts, _next, _prev = await _window(session, thread, around=old.id)

    assert "повідомлення 05" in texts


async def test_the_anchor_lands_mid_window_with_the_answer_already_under_it(session, thread):
    old = thread["messages"][20]

    texts, _next, _prev = await _window(session, thread, around=old.id)

    at = texts.index("повідомлення 20")
    assert at > 0, "messages newer than the hit are loaded too"
    assert len(texts) - at > 1, "and older ones under it"
    assert texts[at - 1] == "повідомлення 21"


async def test_a_window_walks_older_the_way_the_normal_page_does(session, thread):
    _texts, next_cursor, _prev = await _window(session, thread, around=thread["messages"][20].id)

    older, _next, _prev = await _window(session, thread, cursor=next_cursor)

    assert older[0] < "повідомлення 16"


async def test_a_window_walks_forward_to_the_newest_and_then_stops(session, thread):
    _texts, _next, prev_cursor = await _window(session, thread, around=thread["messages"][0].id)
    assert prev_cursor is not None

    seen: list[str] = []
    while prev_cursor:
        newer, _next, prev_cursor = await _window(session, thread, after=prev_cursor)
        seen += newer

    assert "повідомлення 39" in seen, "reading forward reaches the live end of the chat"


async def test_reading_forward_returns_messages_newest_first_like_every_other_page(
    session, thread
):
    _texts, _next, prev_cursor = await _window(session, thread, around=thread["messages"][0].id)

    newer, _next, _prev = await _window(session, thread, after=prev_cursor)

    assert newer == sorted(newer, reverse=True)


async def test_an_anchor_i_cannot_see_falls_back_to_the_newest_page(session, thread):
    session.add(
        MessageDeletion(message_id=thread["messages"][5].id, user_id=thread["olena"].id)
    )
    await session.flush()

    texts, _next, prev_cursor = await _window(session, thread, around=thread["messages"][5].id)

    assert texts[0] == "повідомлення 39"
    assert prev_cursor is None


async def test_an_anchor_from_someone_elses_chat_reveals_nothing(session, thread):
    ivan = await _user(session, "+380670000503", "Ivan")
    other = Chat(type="direct")
    session.add(other)
    await session.flush()
    for user in (ivan, thread["pierre"]):
        session.add(ChatMember(chat_id=other.id, user_id=user.id, role="member"))
    await session.flush()
    secret = await send_message(session, ivan, other.id, "стороння розмова", "uk")
    secret.created_at = thread["messages"][20].created_at
    await session.flush()

    texts, _next, _prev = await _window(session, thread, around=secret.id)

    assert "стороння розмова" not in texts
    assert texts[0] == "повідомлення 39", "an unreadable anchor must not move the window"


async def test_an_anchor_that_never_existed_is_not_an_error(session, thread):
    texts, _next, _prev = await _window(session, thread, around=uuid.uuid4())

    assert texts[0] == "повідомлення 39"
