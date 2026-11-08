import uuid

import pytest

from app.core.errors import BadRequestError, ForbiddenError, NotFoundError
from app.models import Chat, ChatMember, Message, User
from app.services import chat as chat_service

pytestmark = pytest.mark.asyncio

_counter = iter(range(1, 9999))


async def _user(session, name: str) -> User:
    user = User(
        phone=f"+38097{next(_counter):07d}", display_name=name, reading_language="uk"
    )
    session.add(user)
    await session.flush()
    return user


async def _group(session, creator, *others, title="Проєкт") -> Chat:
    return await chat_service.create_group_chat(
        session, creator, {u.id for u in others}, title
    )


async def _members(session, chat_id) -> set[uuid.UUID]:
    return await chat_service.chat_member_ids(session, chat_id)


class TestCreating:

    async def test_everyone_named_is_in_it_and_so_is_the_creator(self, session):
        a, b, c = [await _user(session, n) for n in ("A", "B", "C")]

        chat = await _group(session, a, b, c)

        assert await _members(session, chat.id) == {a.id, b.id, c.id}

    async def test_it_is_a_group_and_it_keeps_the_name(self, session):
        a, b = [await _user(session, n) for n in ("A", "B")]

        chat = await _group(session, a, b, title="Дизайн")

        assert chat.type == "group"
        assert chat.title == "Дизайн"

    async def test_naming_yourself_alongside_one_other_is_still_a_pair(self, session):
        a, b = [await _user(session, n) for n in ("A", "B")]

        chat = await chat_service.create_group_chat(session, a, {a.id, b.id}, "Дубль")

        assert await _members(session, chat.id) == {a.id, b.id}

    async def test_a_group_of_one_is_refused(self, session):
        a = await _user(session, "A")

        with pytest.raises(BadRequestError):
            await chat_service.create_group_chat(session, a, {a.id}, "Сам із собою")

    async def test_a_stranger_id_is_refused_rather_than_silently_dropped(self, session):
        a, b = [await _user(session, n) for n in ("A", "B")]

        with pytest.raises(NotFoundError):
            await chat_service.create_group_chat(session, a, {b.id, uuid.uuid4()}, "Привид")

    async def test_it_stops_at_the_ceiling(self, session, monkeypatch):
        monkeypatch.setattr(chat_service, "MAX_GROUP_MEMBERS", 3)
        a, b, c, d = [await _user(session, n) for n in ("A", "B", "C", "D")]

        with pytest.raises(BadRequestError):
            await _group(session, a, b, c, d)

    async def test_two_groups_of_the_same_people_are_two_chats(self, session):
        a, b = [await _user(session, n) for n in ("A", "B")]

        first = await _group(session, a, b, title="Планування")
        second = await _group(session, a, b, title="Обід")

        assert first.id != second.id
        assert first.direct_key is None and second.direct_key is None


class TestMembership:

    async def test_a_plain_member_may_add_someone(self, session):
        a, b, c = [await _user(session, n) for n in ("A", "B", "C")]
        chat = await _group(session, a, b)

        added, _ = await chat_service.add_group_members(session, chat.id, b.id, {c.id})

        assert added == {c.id}
        assert await _members(session, chat.id) == {a.id, b.id, c.id}

    async def test_adding_someone_already_there_changes_nothing(self, session):
        a, b = [await _user(session, n) for n in ("A", "B")]
        chat = await _group(session, a, b)

        added, _ = await chat_service.add_group_members(session, chat.id, a.id, {b.id})

        assert added == set()
        assert await _members(session, chat.id) == {a.id, b.id}

    async def test_an_outsider_cannot_add_anyone(self, session):
        a, b, c, outsider = [await _user(session, n) for n in ("A", "B", "C", "O")]
        chat = await _group(session, a, b)

        with pytest.raises(NotFoundError):
            await chat_service.add_group_members(session, chat.id, outsider.id, {c.id})

    async def test_a_member_may_remove_another(self, session):
        a, b, c = [await _user(session, n) for n in ("A", "B", "C")]
        chat = await _group(session, a, b, c)

        gone, _, _ = await chat_service.remove_group_member(session, chat.id, a.id, c.id)

        assert gone is False
        assert await _members(session, chat.id) == {a.id, b.id}

    async def test_removing_yourself_is_how_you_leave(self, session):
        a, b, c = [await _user(session, n) for n in ("A", "B", "C")]
        chat = await _group(session, a, b, c)

        await chat_service.remove_group_member(session, chat.id, b.id, b.id)

        assert await _members(session, chat.id) == {a.id, c.id}

    async def test_someone_who_left_can_no_longer_read_it(self, session):
        a, b = [await _user(session, n) for n in ("A", "B")]
        chat = await _group(session, a, b)

        await chat_service.remove_group_member(session, chat.id, b.id, b.id)

        with pytest.raises(NotFoundError):
            await chat_service.get_chat_item(session, chat.id, b.id)

    async def test_the_last_one_out_takes_the_room(self, session):
        a, b = [await _user(session, n) for n in ("A", "B")]
        chat = await _group(session, a, b)
        await chat_service.remove_group_member(session, chat.id, b.id, b.id)

        gone, _, _ = await chat_service.remove_group_member(session, chat.id, a.id, a.id)

        assert gone is True
        assert await session.get(Chat, chat.id) is None

    async def test_removing_a_non_member_is_an_error_not_a_silent_success(self, session):
        a, b, stranger = [await _user(session, n) for n in ("A", "B", "S")]
        chat = await _group(session, a, b)

        with pytest.raises(NotFoundError):
            await chat_service.remove_group_member(session, chat.id, a.id, stranger.id)

    async def test_messages_of_someone_removed_stay_in_the_history(self, session):
        a, b = [await _user(session, n) for n in ("A", "B")]
        chat = await _group(session, a, b)
        message = Message(
            chat_id=chat.id, sender_id=b.id, source_lang="uk", original_text="До зустрічі"
        )
        session.add(message)
        await session.flush()

        await chat_service.remove_group_member(session, chat.id, a.id, b.id)

        assert await session.get(Message, message.id) is not None


class TestRenaming:

    async def test_a_member_may_rename_it(self, session):
        a, b = [await _user(session, n) for n in ("A", "B")]
        chat = await _group(session, a, b, title="Старе")

        await chat_service.rename_group(session, chat.id, b.id, "Нове")

        assert (await session.get(Chat, chat.id)).title == "Нове"

    async def test_it_leaves_a_line_carrying_the_new_name(self, session):
        a, b = [await _user(session, n) for n in ("A", "B")]
        chat = await _group(session, a, b, title="Старе")

        _, event = await chat_service.rename_group(session, chat.id, b.id, "Нове")

        assert event is not None
        assert (event.kind, event.title, event.actor_id) == ("group_renamed", "Нове", b.id)
        assert event.target_id is None

    async def test_saving_the_name_it_already_has_is_not_an_event(self, session):
        a, b = [await _user(session, n) for n in ("A", "B")]
        chat = await _group(session, a, b, title="Старе")

        _, event = await chat_service.rename_group(session, chat.id, b.id, "Старе")

        assert event is None

    async def test_an_outsider_cannot_rename_it(self, session):
        a, b, outsider = [await _user(session, n) for n in ("A", "B", "O")]
        chat = await _group(session, a, b)

        with pytest.raises(NotFoundError):
            await chat_service.rename_group(session, chat.id, outsider.id, "Захоплено")


class TestDirectChatsAreNotGroups:

    async def test_a_direct_chat_cannot_be_renamed(self, session):
        a, b = [await _user(session, n) for n in ("A", "B")]
        chat, _ = await chat_service.open_direct_chat(session, a, b.id)

        with pytest.raises(BadRequestError):
            await chat_service.rename_group(session, chat.id, a.id, "Не група")

    async def test_a_direct_chat_cannot_gain_a_third_person(self, session):
        a, b, c = [await _user(session, n) for n in ("A", "B", "C")]
        chat, _ = await chat_service.open_direct_chat(session, a, b.id)

        with pytest.raises(BadRequestError):
            await chat_service.add_group_members(session, chat.id, a.id, {c.id})

    async def test_you_cannot_leave_a_direct_chat_this_way(self, session):
        a, b = [await _user(session, n) for n in ("A", "B")]
        chat, _ = await chat_service.open_direct_chat(session, a, b.id)

        with pytest.raises(BadRequestError):
            await chat_service.remove_group_member(session, chat.id, a.id, a.id)

    async def test_a_group_cannot_be_hidden_for_yourself_either(self, session):
        a, b = [await _user(session, n) for n in ("A", "B")]
        chat = await _group(session, a, b)

        with pytest.raises(ForbiddenError):
            await chat_service.delete_chat(session, chat.id, a.id, "me")

        assert await _members(session, chat.id) == {a.id, b.id}

    async def test_a_direct_chat_can_still_be_hidden_for_yourself(self, session):
        a, b = [await _user(session, n) for n in ("A", "B")]
        chat, _ = await chat_service.open_direct_chat(session, a, b.id)

        await chat_service.delete_chat(session, chat.id, a.id, "me")

        assert not [i for i in await chat_service.list_chats(session, a.id) if i["chat"].id == chat.id]

    async def test_a_group_cannot_be_deleted_for_everyone(self, session):
        a, b = [await _user(session, n) for n in ("A", "B")]
        chat = await _group(session, a, b)

        with pytest.raises(ForbiddenError):
            await chat_service.delete_chat(session, chat.id, a.id, "everyone")


class TestTheRestOfTheAppSeesTheGroup:

    async def test_it_shows_up_in_the_chat_list_with_everyone_in_it(self, session):
        a, b, c = [await _user(session, n) for n in ("A", "B", "C")]
        chat = await _group(session, a, b, c, title="Реліз")

        items = await chat_service.list_chats(session, a.id)

        item = next(i for i in items if i["chat"].id == chat.id)
        assert item["chat"].title == "Реліз"
        assert {u.id for u in item["participants"]} == {a.id, b.id, c.id}

    async def test_the_tick_waits_for_the_slowest_of_three(self, session):
        a, b, c = [await _user(session, n) for n in ("A", "B", "C")]
        chat = await _group(session, a, b, c)

        await chat_service.mark_read(session, chat.id, b.id)
        items = await chat_service.list_chats(session, a.id)
        assert next(i for i in items if i["chat"].id == chat.id)["others_read_at"] is None

        await chat_service.mark_read(session, chat.id, c.id)
        items = await chat_service.list_chats(session, a.id)
        assert next(i for i in items if i["chat"].id == chat.id)["others_read_at"] is not None

    async def test_everyone_in_it_counts_as_a_presence_partner(self, session):
        a, b, c = [await _user(session, n) for n in ("A", "B", "C")]
        await _group(session, a, b, c)

        assert await chat_service.chat_partner_ids(session, a.id) == {b.id, c.id}

    async def test_a_sent_message_reaches_every_member(self, session):
        a, b, c = [await _user(session, n) for n in ("A", "B", "C")]
        chat = await _group(session, a, b, c)

        message = await chat_service.send_message(session, a, chat.id, "Привіт усім", "uk")

        assert message.chat_id == chat.id
        assert await _members(session, chat.id) == {a.id, b.id, c.id}


class TestSystemLines:

    async def _events(self, session, chat_id):
        from sqlalchemy import select

        from app.models import ChatEvent

        return list(
            await session.scalars(
                select(ChatEvent)
                .where(ChatEvent.chat_id == chat_id)
                .order_by(ChatEvent.created_at)
            )
        )

    async def test_adding_someone_leaves_a_line_naming_both_people(self, session):
        a, b, c = [await _user(session, n) for n in ("A", "B", "C")]
        chat = await _group(session, a, b)

        await chat_service.add_group_members(session, chat.id, a.id, {c.id})

        (event,) = await self._events(session, chat.id)
        assert event.kind == "member_added"
        assert event.actor_id == a.id
        assert event.target_id == c.id
        assert event.lang is None

    async def test_adding_two_people_leaves_two_lines(self, session):
        a, b, c, d = [await _user(session, n) for n in ("A", "B", "C", "D")]
        chat = await _group(session, a, b)

        await chat_service.add_group_members(session, chat.id, a.id, {c.id, d.id})

        events = await self._events(session, chat.id)
        assert {e.target_id for e in events} == {c.id, d.id}

    async def test_adding_someone_already_there_leaves_no_line(self, session):
        a, b = [await _user(session, n) for n in ("A", "B")]
        chat = await _group(session, a, b)

        await chat_service.add_group_members(session, chat.id, a.id, {b.id})

        assert await self._events(session, chat.id) == []

    async def test_being_removed_and_leaving_are_different_lines(self, session):
        a, b, c = [await _user(session, n) for n in ("A", "B", "C")]
        chat = await _group(session, a, b, c)

        await chat_service.remove_group_member(session, chat.id, a.id, c.id)
        await chat_service.remove_group_member(session, chat.id, b.id, b.id)

        removed, left = await self._events(session, chat.id)
        assert (removed.kind, removed.actor_id, removed.target_id) == ("member_removed", a.id, c.id)
        assert (left.kind, left.actor_id, left.target_id) == ("member_left", b.id, b.id)

    async def test_the_last_one_out_leaves_no_line_for_nobody_to_read(self, session):
        a, b = [await _user(session, n) for n in ("A", "B")]
        chat = await _group(session, a, b)
        await chat_service.remove_group_member(session, chat.id, b.id, b.id)

        _, event, _ = await chat_service.remove_group_member(session, chat.id, a.id, a.id)

        assert event is None

    async def test_the_lines_come_back_with_the_history(self, session):
        a, b, c = [await _user(session, n) for n in ("A", "B", "C")]
        chat = await _group(session, a, b)
        await chat_service.add_group_members(session, chat.id, a.id, {c.id})

        _, events, *_ = await chat_service.list_messages(session, chat.id, a.id, "uk")

        (event, actor_name, target_name) = events[0]
        assert event.kind == "member_added"
        assert actor_name == "A"
        assert target_name == "C"

    async def test_a_membership_line_never_counts_as_unread(self, session):
        a, b, c = [await _user(session, n) for n in ("A", "B", "C")]
        chat = await _group(session, a, b)
        await chat_service.mark_read(session, chat.id, b.id)

        await chat_service.add_group_members(session, chat.id, a.id, {c.id})

        item = await chat_service.get_chat_item(session, chat.id, b.id)
        assert item["unread_count"] == 0
        assert item["last_message"] is None

    async def test_the_frame_carries_both_names(self, session):
        a, b, c = [await _user(session, n) for n in ("A", "B", "C")]
        chat = await _group(session, a, b)
        _, events = await chat_service.add_group_members(session, chat.id, a.id, {c.id})

        frame = chat_service.chat_event_frame(events[0], "A", "C")

        assert frame["type"] == "chat.event"
        assert frame["payload"]["actor_name"] == "A"
        assert frame["payload"]["target_name"] == "C"
        assert frame["payload"]["kind"] == "member_added"
