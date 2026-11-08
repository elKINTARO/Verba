import uuid

import pytest

from app.core.errors import BadRequestError, NotFoundError
from app.models import Contact, User
from app.services.contacts import (
    add_contact,
    contact_ids,
    find_by_phone,
    list_contacts,
    remove_contact,
    rename_contact,
)

OLENA = "+380671234567"
PIERRE = "+33612345678"

ALL_BUT_FOUR = "3361234"
ALL_BUT_FIVE = "336123"


async def _user(session, phone, name):
    user = User(phone=phone, display_name=name, reading_language="uk")
    session.add(user)
    await session.flush()
    return user


@pytest.fixture
async def people(session):
    olena = await _user(session, OLENA, "Olena")
    pierre = await _user(session, PIERRE, "Pierre")
    return dict(olena=olena, pierre=pierre)


async def _found(session, searcher, typed):
    return [u.display_name for u in await find_by_phone(session, searcher.id, typed)]


class TestFindingSomeoneByNumber:
    async def test_the_whole_number_finds_them(self, session, people):
        assert await _found(session, people["olena"], PIERRE) == ["Pierre"]

    async def test_punctuation_and_spacing_do_not_matter(self, session, people):
        assert await _found(session, people["olena"], "+33 (6) 12-34-56-78") == ["Pierre"]

    async def test_the_last_four_digits_may_still_be_missing(self, session, people):
        assert await _found(session, people["olena"], ALL_BUT_FOUR) == ["Pierre"]

    async def test_five_missing_digits_find_nobody(self, session, people):
        assert await _found(session, people["olena"], ALL_BUT_FIVE) == []

    async def test_a_country_code_alone_reveals_nobody(self, session, people):
        assert await _found(session, people["olena"], "+33") == []
        assert await _found(session, people["olena"], "380") == []
        assert await _found(session, people["olena"], "+380671") == []

    async def test_digits_from_the_middle_match_nothing(self, session, people):
        assert await _found(session, people["olena"], "1234567") == []

    async def test_a_wrong_digit_finds_nobody(self, session, people):
        wrong = PIERRE[:-5] + "9" + PIERRE[-4:]

        assert await _found(session, people["olena"], wrong) == []

    async def test_you_never_find_yourself(self, session, people):
        assert await _found(session, people["olena"], OLENA) == []

    async def test_an_account_with_no_number_cannot_surface(self, session, people):
        session.add(User(display_name="No Number", reading_language="en"))
        await session.flush()

        assert await _found(session, people["olena"], "0000000000") == []

    async def test_nothing_matches_an_empty_query(self, session, people):
        assert await _found(session, people["olena"], "") == []
        assert await _found(session, people["olena"], "   ") == []

    async def test_a_half_typed_number_never_reaches_the_database(self, session, people):
        assert await find_by_phone(None, people["olena"].id, "336") == []  # type: ignore[arg-type]


class TestTheAddressBook:
    async def test_it_starts_empty(self, session, people):
        assert await list_contacts(session, people["olena"].id) == []

    async def test_adding_someone_puts_them_in_it(self, session, people):
        await add_contact(session, people["olena"].id, people["pierre"].id)

        assert [u.display_name for _c, u in await list_contacts(session, people["olena"].id)] == [
            "Pierre"
        ]

    async def test_adding_is_one_sided(self, session, people):
        await add_contact(session, people["olena"].id, people["pierre"].id)

        assert await list_contacts(session, people["pierre"].id) == []

    async def test_adding_twice_is_still_one_contact(self, session, people):
        await add_contact(session, people["olena"].id, people["pierre"].id)
        await add_contact(session, people["olena"].id, people["pierre"].id)

        assert len(await list_contacts(session, people["olena"].id)) == 1

    async def test_you_cannot_add_yourself(self, session, people):
        with pytest.raises(BadRequestError):
            await add_contact(session, people["olena"].id, people["olena"].id)

    async def test_you_cannot_add_someone_who_does_not_exist(self, session, people):
        with pytest.raises(NotFoundError):
            await add_contact(session, people["olena"].id, uuid.uuid4())

    async def test_renaming_keeps_their_own_name_intact(self, session, people):
        await add_contact(session, people["olena"].id, people["pierre"].id)

        contact, user = await rename_contact(
            session, people["olena"].id, people["pierre"].id, "П'єр бухгалтерія"
        )

        assert contact.alias == "П'єр бухгалтерія"
        assert user.display_name == "Pierre", "the other side never sees my name for them"

    async def test_clearing_the_alias_puts_their_real_name_back(self, session, people):
        await add_contact(session, people["olena"].id, people["pierre"].id)
        await rename_contact(session, people["olena"].id, people["pierre"].id, "Бухгалтер")

        contact, _user = await rename_contact(session, people["olena"].id, people["pierre"].id, "   ")

        assert contact.alias is None

    async def test_renaming_someone_who_is_not_a_contact_fails(self, session, people):
        with pytest.raises(NotFoundError):
            await rename_contact(session, people["olena"].id, people["pierre"].id, "X")

    async def test_i_cannot_rename_a_contact_in_someone_elses_book(self, session, people):
        ivan = await _user(session, "+380500000003", "Ivan")
        await add_contact(session, ivan.id, people["pierre"].id)
        await rename_contact(session, ivan.id, people["pierre"].id, "Мій бухгалтер")

        with pytest.raises(NotFoundError):
            await rename_contact(session, people["olena"].id, people["pierre"].id, "Чуже")

        theirs = [c.alias for c, _u in await list_contacts(session, ivan.id)]
        assert theirs == ["Мій бухгалтер"], "another book must be untouched"

    async def test_removing_takes_them_out(self, session, people):
        await add_contact(session, people["olena"].id, people["pierre"].id)

        await remove_contact(session, people["olena"].id, people["pierre"].id)

        assert await list_contacts(session, people["olena"].id) == []

    async def test_removing_someone_you_never_added_fails(self, session, people):
        with pytest.raises(NotFoundError):
            await remove_contact(session, people["olena"].id, people["pierre"].id)

    async def test_i_cannot_delete_a_contact_out_of_someone_elses_book(self, session, people):
        ivan = await _user(session, "+380500000001", "Ivan")
        await add_contact(session, ivan.id, people["pierre"].id)

        with pytest.raises(NotFoundError):
            await remove_contact(session, people["olena"].id, people["pierre"].id)
        assert len(await list_contacts(session, ivan.id)) == 1

    async def test_the_book_is_ordered_by_the_name_i_see(self, session, people):
        zed = await _user(session, "+380500000002", "Zed")
        await add_contact(session, people["olena"].id, zed.id)
        await add_contact(session, people["olena"].id, people["pierre"].id)
        await rename_contact(session, people["olena"].id, zed.id, "Andriy")

        names = [c.alias or u.display_name for c, u in await list_contacts(session, people["olena"].id)]
        assert names == ["Andriy", "Pierre"]

    async def test_contact_ids_answers_who_is_already_known(self, session, people):
        await add_contact(session, people["olena"].id, people["pierre"].id)

        assert await contact_ids(session, people["olena"].id) == {people["pierre"].id}
        assert await contact_ids(session, people["pierre"].id) == set()


async def test_deleting_an_account_takes_it_out_of_everyone_elses_book(session, people):
    await add_contact(session, people["olena"].id, people["pierre"].id)

    await session.delete(people["pierre"])
    await session.flush()

    assert await list_contacts(session, people["olena"].id) == []


async def test_the_database_itself_refuses_a_contact_to_yourself(session, people):
    from sqlalchemy.exc import IntegrityError

    session.add(Contact(owner_id=people["olena"].id, contact_user_id=people["olena"].id))
    with pytest.raises(IntegrityError):
        await session.flush()
    await session.rollback()


def test_a_search_keeps_only_the_digits_a_phone_number_is_made_of():
    from app.services.contacts import digits_only

    assert digits_only("+380 (50) 123-45") == "3805012345"
    assert digits_only("380501234٥") == "380501234"
