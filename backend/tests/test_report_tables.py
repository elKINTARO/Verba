import uuid

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import ContentReport, User
from app.models.content_report import REASONS, STATUSES


async def _reporter(session) -> User:
    user = User(phone=None, display_name="Olena", reading_language="uk")
    session.add(user)
    await session.flush()
    return user


async def _report(session, **fields) -> None:
    reporter = await _reporter(session)
    async with session.begin_nested():
        session.add(ContentReport(reporter_id=reporter.id, snapshot={}, **fields))
        await session.flush()


@pytest.mark.parametrize("reason", REASONS)
async def test_the_database_takes_every_reason_the_model_offers(session, reason):
    await _report(session, reason=reason)


@pytest.mark.parametrize("status", STATUSES)
async def test_the_database_takes_every_status_the_model_offers(session, status):
    await _report(session, reason="spam", status=status)


@pytest.mark.parametrize("field", ["reason", "status"])
async def test_the_database_refuses_a_value_nobody_listed(session, field):
    fields = {"reason": "spam", field: f"made-up-{uuid.uuid4().hex[:4]}"}

    with pytest.raises(IntegrityError):
        await _report(session, **fields)
