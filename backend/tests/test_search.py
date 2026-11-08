import datetime as dt

import pytest

from app.models import Chat, ChatMember, Message, MessageDeletion, MessageTranslation, User
from app.services.chat import send_message
from app.services.search import search_messages


async def _user(session, phone, name, lang):
    user = User(phone=phone, display_name=name, reading_language=lang)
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


async def _translate(session, message: Message, target_lang: str, text: str):
    session.add(
        MessageTranslation(
            message_id=message.id,
            target_lang=target_lang,
            translated_text=text,
            provider="test",
            model="test",
        )
    )
    await session.flush()


async def _found(session, user, query, **kwargs):
    hits, _truncated = await search_messages(session, user.id, query, user.reading_language, **kwargs)
    return [text for _, text in hits]


@pytest.fixture
async def pair(session):
    olena = await _user(session, "+380670000401", "Olena", "uk")
    pierre = await _user(session, "+380670000402", "Pierre", "fr")
    chat = await _chat(session, olena, pierre)

    mine = await send_message(session, olena, chat.id, "Надішли документи завтра", "uk")
    await _translate(session, mine, "fr", "Envoie les documents demain")

    theirs = await send_message(session, pierre, chat.id, "Le contrat est signé", "fr")
    await _translate(session, theirs, "uk", "Договір підписано")

    return dict(olena=olena, pierre=pierre, chat=chat, mine=mine, theirs=theirs)


async def test_i_find_my_own_message_by_my_own_words(session, pair):
    assert await _found(session, pair["olena"], "документи") == ["Надішли документи завтра"]


async def test_i_find_their_message_by_searching_in_my_language(session, pair):
    assert await _found(session, pair["olena"], "Договір") == ["Договір підписано"]


async def test_the_same_message_reads_differently_to_each_side(session, pair):
    assert await _found(session, pair["pierre"], "documents") == ["Envoie les documents demain"]
    assert await _found(session, pair["olena"], "документи") == ["Надішли документи завтра"]


async def test_a_hit_shows_the_text_i_read_even_when_the_original_matched(session, pair):
    quoted = await send_message(session, pair["pierre"], pair["chat"].id, "IBAN FR76 3000", "fr")
    await _translate(session, quoted, "uk", "IBAN FR76 3000 — ось рахунок")

    assert await _found(session, pair["olena"], "FR76") == ["IBAN FR76 3000 — ось рахунок"]


async def test_newest_first(session, pair):
    later = await send_message(session, pair["olena"], pair["chat"].id, "документи готові", "uk")
    later.created_at = dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=5)
    await session.flush()

    assert (await _found(session, pair["olena"], "документи"))[0] == "документи готові"


async def test_a_stranger_cannot_search_a_chat_they_are_not_in(session, pair):
    ivan = await _user(session, "+380670000403", "Ivan", "uk")
    await _chat(session, ivan, pair["pierre"])

    assert await _found(session, ivan, "Договір") == []
    assert await _found(session, ivan, "документи") == []


async def test_a_deleted_message_is_not_findable(session, pair):
    pair["theirs"].deleted_at = dt.datetime.now(dt.timezone.utc)
    await session.flush()

    assert await _found(session, pair["olena"], "Договір") == []


async def test_a_message_i_deleted_for_myself_is_not_findable_by_me(session, pair):
    session.add(MessageDeletion(message_id=pair["theirs"].id, user_id=pair["olena"].id))
    await session.flush()

    assert await _found(session, pair["olena"], "Договір") == []
    assert await _found(session, pair["pierre"], "contrat") == ["Le contrat est signé"]


async def test_clearing_a_chat_hides_what_came_before_it(session, pair):
    await session.execute(
        ChatMember.__table__.update()
        .where(ChatMember.chat_id == pair["chat"].id, ChatMember.user_id == pair["olena"].id)
        .values(hidden_at=pair["theirs"].created_at + dt.timedelta(milliseconds=1))
    )
    await session.flush()

    assert await _found(session, pair["olena"], "Договір") == []


async def test_a_percent_sign_is_looked_for_not_treated_as_a_wildcard(session, pair):
    await send_message(session, pair["olena"], pair["chat"].id, "знижка 50% на все", "uk")

    assert await _found(session, pair["olena"], "50%") == ["знижка 50% на все"]
    assert await _found(session, pair["olena"], "%на") == []


async def test_too_short_a_query_returns_nothing_rather_than_everything(session, pair):
    assert await _found(session, pair["olena"], "д") == []
    assert await _found(session, pair["olena"], " ") == []


async def test_a_backslash_or_underscore_is_a_character_not_a_pattern(session, pair):
    await send_message(session, pair["olena"], pair["chat"].id, "файл C:\\звіт_2026", "uk")

    await send_message(session, pair["olena"], pair["chat"].id, "файл C:\\звіт 2026", "uk")

    assert await _found(session, pair["olena"], "звіт_2026") == ["файл C:\\звіт_2026"]
    assert sorted(await _found(session, pair["olena"], "C:\\звіт")) == [
        "файл C:\\звіт 2026",
        "файл C:\\звіт_2026",
    ]


async def test_an_archived_chat_is_still_searchable(session, pair):
    await session.execute(
        ChatMember.__table__.update()
        .where(ChatMember.chat_id == pair["chat"].id, ChatMember.user_id == pair["olena"].id)
        .values(archived_at=dt.datetime.now(dt.timezone.utc))
    )
    await session.flush()

    assert await _found(session, pair["olena"], "Договір") == ["Договір підписано"]


async def test_a_cut_off_list_says_so_instead_of_looking_complete(session, pair):
    for i in range(4):
        await send_message(session, pair["olena"], pair["chat"].id, f"звіт {i}", "uk")

    hits, truncated = await search_messages(session, pair["olena"].id, "звіт", "uk", limit=2)
    assert len(hits) == 2 and truncated is True

    hits, truncated = await search_messages(session, pair["olena"].id, "звіт", "uk", limit=10)
    assert len(hits) == 4 and truncated is False
