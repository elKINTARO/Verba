import ast
import uuid
from pathlib import Path

import pytest

from sqlalchemy import select

from app.core.errors import BadRequestError
from app.models import AllowedPhone
from app.services import allowlist


def _number() -> str:
    return f"+38067{uuid.uuid4().int % 10_000_000:07d}"


async def _clear(session, phone):
    await allowlist.remove(session, phone)
    await session.commit()


async def test_spacing_and_punctuation_do_not_make_a_second_person(session):
    phone = _number()
    spaced = f"{phone[:4]} {phone[4:6]} {phone[6:9]}-{phone[9:11]}-{phone[11:]}"

    await allowlist.add(session, phone, "Іван", None)
    await allowlist.add(session, spaced, None, None)

    rows = list(
        await session.scalars(
            select(AllowedPhone.phone).where(AllowedPhone.phone.in_([phone, spaced]))
        )
    )
    assert rows == [phone]
    assert await allowlist.is_allowed(session, spaced) is True
    await _clear(session, phone)


async def test_an_unlisted_number_is_refused(session):
    assert await allowlist.is_allowed(session, _number()) is False


async def test_junk_is_rejected_rather_than_stored(session):
    for junk in ("not-a-number", "12345", "", "+0 123 456 789"):
        with pytest.raises(BadRequestError):
            await allowlist.is_allowed(session, junk)


async def test_re_adding_keeps_the_note_when_none_is_given(session):
    phone = _number()
    await allowlist.add(session, phone, "Іван, бухгалтерія", None)

    await allowlist.add(session, phone, None, None)

    row = await session.get(AllowedPhone, phone)
    assert row.note == "Іван, бухгалтерія"
    await _clear(session, phone)


async def test_re_adding_with_a_new_note_corrects_it(session):
    phone = _number()
    await allowlist.add(session, phone, "Іван", None)

    await allowlist.add(session, phone, "Іван Петренко", None)

    row = await session.get(AllowedPhone, phone)
    assert row.note == "Іван Петренко"
    await _clear(session, phone)


async def test_remove_reports_whether_anything_was_there(session):
    phone = _number()
    await allowlist.add(session, phone, None, None)

    assert await allowlist.remove(session, phone) is True
    assert await allowlist.remove(session, phone) is False
    assert await allowlist.is_allowed(session, phone) is False
    await session.commit()


async def test_the_listing_puts_the_newest_first(session):
    first, second = _number(), _number()
    await allowlist.add(session, first, "перший", None)
    await session.commit()
    await allowlist.add(session, second, "другий", None)
    await session.commit()

    phones = [row.phone for row in await allowlist.listing(session)]

    assert phones.index(second) < phones.index(first)
    for phone in (first, second):
        await _clear(session, phone)


async def test_numbers_added_together_still_come_back_in_a_fixed_order(session):
    a, b = "+380670000001", "+380670000002"
    await allowlist.add(session, b, None, None)
    await allowlist.add(session, a, None, None)

    same_instant = [
        row.phone for row in await allowlist.listing(session) if row.phone in (a, b)
    ]

    assert same_instant == [a, b]
    for phone in (a, b):
        await _clear(session, phone)


APP = Path(__file__).resolve().parents[1] / "app"
ALLOWLIST = "app.services.allowlist"


def _callers_of_remove():
    for path in APP.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        names = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module == "app.services":
                names |= {a.asname or a.name for a in node.names if a.name == "allowlist"}
            elif isinstance(node, ast.ImportFrom) and node.module == ALLOWLIST:
                if any(a.name == "remove" for a in node.names):
                    yield path.relative_to(APP.parent).as_posix()
            elif isinstance(node, ast.Import):
                names |= {a.asname for a in node.names if a.name == ALLOWLIST and a.asname}
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Attribute)
                and node.attr == "remove"
                and isinstance(node.value, ast.Name)
                and node.value.id in names
            ):
                yield path.relative_to(APP.parent).as_posix()


def test_only_revoking_a_person_takes_a_number_off_the_list():
    assert set(_callers_of_remove()) == {"app/services/users.py"}


def test_nothing_else_touches_the_table_behind_the_list():
    reaching = {
        path.relative_to(APP.parent).as_posix()
        for path in APP.rglob("*.py")
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.ImportFrom)
        and any(a.name == "AllowedPhone" for a in node.names)
    }

    assert reaching <= {"app/services/allowlist.py", "app/models/__init__.py"}
