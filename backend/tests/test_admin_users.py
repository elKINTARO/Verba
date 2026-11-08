from sqlalchemy import event, text

from app.models import User
from conftest import allow_phone, next_test_phone, signup


def _by_phone(rows: list[dict], phone: str) -> dict | None:
    return next((r for r in rows if r["phone"] == phone), None)


async def test_a_listed_number_with_no_account_reads_as_not_yet_signed_in(client, admin):
    _, auth = admin
    invited = next_test_phone()
    await allow_phone(invited)

    row = _by_phone((await client.get("/api/admin/users", headers=auth)).json(), invited)

    assert row["has_access"] is True
    assert row["has_account"] is False
    assert row["user_id"] is None
    assert row["display_name"] is None


async def test_an_account_shows_its_name_and_language(client, admin):
    admin_id, auth = admin

    rows = (await client.get("/api/admin/users", headers=auth)).json()
    mine = next(r for r in rows if r["user_id"] == admin_id)

    assert mine["has_account"] is True
    assert mine["display_name"] == "Boss"
    assert mine["reading_language"]
    assert mine["is_admin"] is True


async def test_someone_taken_off_the_list_is_still_on_the_screen(client, admin, session):
    _, auth = admin
    gone_id, _ = await signup(client, "Left the company")
    phone = await session.scalar(text("SELECT phone FROM users WHERE id = :id"), {"id": gone_id})
    await session.execute(text("DELETE FROM allowed_phones WHERE phone = :p"), {"p": phone})
    await session.commit()

    row = _by_phone((await client.get("/api/admin/users", headers=auth)).json(), phone)

    assert row["has_access"] is False
    assert row["has_account"] is True
    assert row["display_name"] == "Left the company"


async def test_the_whole_list_costs_one_query(client, admin, session):
    _, auth = admin
    for _ in range(10):
        await allow_phone(next_test_phone())

    statements: list[str] = []

    def record(conn, cursor, statement, *_args):
        statements.append(statement)

    engine = session.bind.sync_engine
    event.listen(engine, "before_cursor_execute", record)
    try:
        r = await client.get("/api/admin/users", headers=auth)
    finally:
        event.remove(engine, "before_cursor_execute", record)

    selects = [s for s in statements if s.lstrip().upper().startswith("SELECT")]
    assert r.status_code == 200
    assert len(selects) == 2, selects


async def test_a_number_and_its_account_are_one_row_not_two(client, admin):
    _, auth = admin
    user_id, _ = await signup(client, "Only once")

    rows = (await client.get("/api/admin/users", headers=auth)).json()
    mine = [r for r in rows if r["user_id"] == user_id]

    assert len(mine) == 1
    assert mine[0]["has_access"] is True
    assert mine[0]["has_account"] is True


async def test_access_first_then_the_revoked(client, admin, session):
    _, auth = admin
    gone_id, _ = await signup(client, "Gone")
    await session.execute(
        text("DELETE FROM allowed_phones WHERE phone = (SELECT phone FROM users WHERE id = :id)"),
        {"id": gone_id},
    )
    await session.commit()
    await allow_phone(next_test_phone())

    rows = (await client.get("/api/admin/users", headers=auth)).json()
    access = [r["has_access"] for r in rows]

    assert access == sorted(access, reverse=True)
    assert access[-1] is False


async def test_an_ordinary_user_gets_nothing(client):
    _, auth = await signup(client)

    r = await client.get("/api/admin/users", headers=auth)

    assert r.status_code == 403
    assert "phone" not in r.text


async def test_a_user_with_no_phone_at_all_does_not_break_the_list(client, admin, session):
    _, auth = admin
    session.add(User(phone=None, display_name="Phoneless", reading_language="en"))
    await session.commit()

    r = await client.get("/api/admin/users", headers=auth)

    assert r.status_code == 200
    assert any(row["display_name"] == "Phoneless" for row in r.json())


async def test_a_number_nobody_has_used_yet_reads_false_not_null(client, admin):
    _, auth = admin
    invited = next_test_phone()
    await allow_phone(invited)

    row = _by_phone((await client.get("/api/admin/users", headers=auth)).json(), invited)

    assert row["is_admin"] is False
    assert row["display_name"] is None
