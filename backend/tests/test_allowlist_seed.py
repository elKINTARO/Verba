import importlib.util
import pathlib
import uuid

from sqlalchemy import delete, select, text

from app.models import AllowedPhone, User


def _seed_sql() -> str:
    path = (
        pathlib.Path(__file__).resolve().parents[1]
        / "alembic"
        / "versions"
        / "0024_admin_and_allowlist.py"
    )
    spec = importlib.util.spec_from_file_location("migration_0024", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.SEED_SQL


async def test_the_seed_copies_every_account_and_skips_the_ones_with_no_number(session):
    tag = uuid.uuid4().hex[:8]
    with_phone = User(phone=f"+38050{tag[:7]}", display_name="Має номер", reading_language="uk")
    without_phone = User(phone=None, display_name="Без номера", reading_language="uk")
    session.add_all([with_phone, without_phone])
    await session.flush()

    await session.execute(text(_seed_sql()))

    allowed = set(await session.scalars(select(AllowedPhone.phone)))
    assert with_phone.phone in allowed
    assert None not in allowed

    await session.execute(delete(AllowedPhone).where(AllowedPhone.phone == with_phone.phone))
    for user in (with_phone, without_phone):
        await session.delete(user)
    await session.commit()


async def test_the_seed_can_run_twice_without_falling_over(session):
    tag = uuid.uuid4().hex[:8]
    user = User(phone=f"+38063{tag[:7]}", display_name="Двічі", reading_language="uk")
    session.add(user)
    await session.flush()

    await session.execute(text(_seed_sql()))
    await session.execute(text(_seed_sql()))

    rows = list(await session.scalars(select(AllowedPhone.phone).where(AllowedPhone.phone == user.phone)))
    assert rows == [user.phone]

    await session.execute(delete(AllowedPhone).where(AllowedPhone.phone == user.phone))
    await session.delete(user)
    await session.commit()
