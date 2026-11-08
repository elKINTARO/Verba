import datetime as dt
import pathlib
import re
import uuid

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.core.errors import BadRequestError, NotFoundError
from app.core.reactions import REACTIONS
from app.models import Chat, ChatMember, Message, MessageDeletion, MessageReaction, User
from app.services.chat import send_message
from app.schemas.ws import ReactionPayload
from app.services.reactions import for_message, set_reaction, summarise

THUMB = "👍"
HEART = "❤️"


async def _user(session, phone, name):
    user = User(phone=phone, display_name=name, reading_language="uk")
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


@pytest.fixture
async def room(session):
    olena = await _user(session, "+380671234567", "Olena")
    pierre = await _user(session, "+33612345678", "Pierre")
    stranger = await _user(session, "+491701234567", "Stranger")
    chat = await _chat(session, olena, pierre)
    message = await send_message(session, olena, chat.id, "Договір підписано", "uk")
    await session.flush()
    return dict(olena=olena, pierre=pierre, stranger=stranger, chat=chat, message=message)


async def _emoji_of(session, message, user):
    return await session.scalar(
        select(MessageReaction.emoji).where(
            MessageReaction.message_id == message.id,
            MessageReaction.user_id == user.id,
        )
    )


class TestReacting:
    async def test_a_reaction_shows_who_left_it(self, session, room):
        await set_reaction(session, room["pierre"].id, room["message"].id, THUMB)

        assert await for_message(session, room["message"].id) == [
            {"emoji": THUMB, "user_ids": [room["pierre"].id]}
        ]

    async def test_choosing_another_emoji_replaces_the_first(self, session, room):
        await set_reaction(session, room["pierre"].id, room["message"].id, THUMB)
        await set_reaction(session, room["pierre"].id, room["message"].id, HEART)

        # One reaction per person: the second choice must move the row, not add one.
        assert await for_message(session, room["message"].id) == [
            {"emoji": HEART, "user_ids": [room["pierre"].id]}
        ]

    async def test_passing_none_takes_the_reaction_off(self, session, room):
        await set_reaction(session, room["pierre"].id, room["message"].id, THUMB)

        await set_reaction(session, room["pierre"].id, room["message"].id, None)

        assert await for_message(session, room["message"].id) == []

    async def test_removing_when_there_was_nothing_is_not_an_error(self, session, room):
        await set_reaction(session, room["pierre"].id, room["message"].id, None)

        assert await for_message(session, room["message"].id) == []

    async def test_i_can_react_to_my_own_message(self, session, room):
        await set_reaction(session, room["olena"].id, room["message"].id, THUMB)

        assert await _emoji_of(session, room["message"], room["olena"]) == THUMB

    async def test_two_people_on_the_same_emoji_are_one_group(self, session, room):
        await set_reaction(session, room["olena"].id, room["message"].id, THUMB)
        await set_reaction(session, room["pierre"].id, room["message"].id, THUMB)

        groups = await for_message(session, room["message"].id)

        assert len(groups) == 1
        assert set(groups[0]["user_ids"]) == {room["olena"].id, room["pierre"].id}

    async def test_the_most_reacted_emoji_comes_first(self, session, room):
        await set_reaction(session, room["olena"].id, room["message"].id, HEART)
        await set_reaction(session, room["pierre"].id, room["message"].id, THUMB)
        third = await _user(session, "+48601234567", "Third")
        session.add(ChatMember(chat_id=room["chat"].id, user_id=third.id, role="member"))
        await session.flush()
        await set_reaction(session, third.id, room["message"].id, THUMB)

        assert [g["emoji"] for g in await for_message(session, room["message"].id)] == [
            THUMB,
            HEART,
        ]


class TestWhoMayReact:
    async def test_someone_outside_the_chat_cannot(self, session, room):
        with pytest.raises(NotFoundError):
            await set_reaction(session, room["stranger"].id, room["message"].id, THUMB)

    async def test_an_unknown_message_id_is_not_found(self, session, room):
        with pytest.raises(NotFoundError):
            await set_reaction(session, room["pierre"].id, uuid.uuid4(), THUMB)

    async def test_a_deleted_message_takes_no_reactions(self, session, room):
        room["message"].deleted_at = room["message"].created_at
        await session.flush()

        with pytest.raises(NotFoundError):
            await set_reaction(session, room["pierre"].id, room["message"].id, THUMB)

    async def test_a_message_i_hid_takes_no_reactions(self, session, room):
        session.add(
            MessageDeletion(message_id=room["message"].id, user_id=room["pierre"].id)
        )
        await session.flush()

        with pytest.raises(NotFoundError):
            await set_reaction(session, room["pierre"].id, room["message"].id, THUMB)

    async def test_clearing_the_chat_puts_its_messages_out_of_reach(self, session, room):
        member = await session.scalar(
            select(ChatMember).where(
                ChatMember.chat_id == room["chat"].id,
                ChatMember.user_id == room["pierre"].id,
            )
        )
        member.hidden_at = room["message"].created_at + dt.timedelta(milliseconds=1)
        await session.flush()

        with pytest.raises(NotFoundError):
            await set_reaction(session, room["pierre"].id, room["message"].id, THUMB)

    async def test_messages_sent_after_the_clear_are_reachable_again(self, session, room):
        member = await session.scalar(
            select(ChatMember).where(
                ChatMember.chat_id == room["chat"].id,
                ChatMember.user_id == room["pierre"].id,
            )
        )
        member.hidden_at = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1)
        await session.flush()

        await set_reaction(session, room["pierre"].id, room["message"].id, THUMB)

        assert await _emoji_of(session, room["message"], room["pierre"]) == THUMB


class TestTheServiceChecksTheSetItself:
    async def test_an_emoji_outside_the_six_is_refused(self, session, room):
        with pytest.raises(BadRequestError):
            await set_reaction(session, room["pierre"].id, room["message"].id, "<img src=x>")

    async def test_nothing_is_written_when_it_is_refused(self, session, room):
        with pytest.raises(BadRequestError):
            await set_reaction(session, room["pierre"].id, room["message"].id, "🎉")

        assert await for_message(session, room["message"].id) == []


class TestReadingAPage:
    async def test_one_query_answers_for_every_message(self, session, room):
        second = await send_message(session, room["olena"], room["chat"].id, "І ще одне", "uk")
        await session.flush()
        await set_reaction(session, room["pierre"].id, room["message"].id, THUMB)
        await set_reaction(session, room["pierre"].id, second.id, HEART)

        grouped = await summarise(session, [room["message"].id, second.id])

        assert grouped[room["message"].id][0]["emoji"] == THUMB
        assert grouped[second.id][0]["emoji"] == HEART

    async def test_a_message_with_none_is_simply_absent(self, session, room):
        assert await summarise(session, [room["message"].id]) == {}

    async def test_an_empty_page_asks_nothing(self, room):
        assert await summarise(None, []) == {}


class TestTheSetIsATrustBoundary:
    def test_anything_outside_the_six_is_rejected(self):
        with pytest.raises(ValidationError):
            ReactionPayload(message_id=uuid.uuid4(), emoji="<img src=x>")

    def test_each_of_the_six_is_accepted(self):
        for emoji in REACTIONS:
            assert ReactionPayload(message_id=uuid.uuid4(), emoji=emoji).emoji == emoji

    def test_none_is_allowed_because_it_means_take_mine_off(self):
        assert ReactionPayload(message_id=uuid.uuid4(), emoji=None).emoji is None


def test_the_client_offers_exactly_the_emoji_the_server_accepts():
    source = (
        pathlib.Path(__file__).resolve().parents[2] / "mobile" / "constants" / "reactions.ts"
    ).read_text(encoding="utf-8")
    listed = re.search(r"REACTIONS\s*=\s*\[([^\]]+)\]", source)
    assert listed, "REACTIONS array not found in mobile/constants/reactions.ts"

    assert re.findall(r'"([^"]+)"', listed.group(1)) == list(REACTIONS)
