from sqlalchemy import text

from conftest import next_test_phone


async def _rows(client, auth) -> list[dict]:
    return (await client.get("/api/admin/users", headers=auth)).json()


async def _row(client, auth, phone: str) -> dict | None:
    return next((r for r in await _rows(client, auth) if r["phone"] == phone), None)


async def test_a_new_number_is_added_with_its_note(client, admin):
    _, auth = admin
    phone = next_test_phone()

    r = await client.post(
        "/api/admin/allowed-phones", json={"phone": phone, "note": "Іван, бухгалтерія"}, headers=auth
    )

    assert r.status_code == 204
    row = await _row(client, auth, phone)
    assert row["has_access"] is True
    assert row["note"] == "Іван, бухгалтерія"
    assert row["has_account"] is False


async def test_adding_the_same_number_twice_is_one_row_not_an_error(client, admin):
    _, auth = admin
    phone = next_test_phone()

    await client.post("/api/admin/allowed-phones", json={"phone": phone}, headers=auth)
    second = await client.post("/api/admin/allowed-phones", json={"phone": phone}, headers=auth)

    assert second.status_code == 204
    assert len([r for r in await _rows(client, auth) if r["phone"] == phone]) == 1


async def test_re_adding_without_a_note_keeps_the_note_there_was(client, admin):
    _, auth = admin
    phone = next_test_phone()
    await client.post("/api/admin/allowed-phones", json={"phone": phone, "note": "Ольга"}, headers=auth)

    await client.post("/api/admin/allowed-phones", json={"phone": phone, "note": "   "}, headers=auth)

    assert (await _row(client, auth, phone))["note"] == "Ольга"


async def test_the_same_number_written_two_ways_is_one_row(client, admin):
    _, auth = admin
    phone = next_test_phone()
    spaced = f"{phone[:4]} {phone[4:7]} {phone[7:]}"

    await client.post("/api/admin/allowed-phones", json={"phone": phone}, headers=auth)
    await client.post("/api/admin/allowed-phones", json={"phone": spaced}, headers=auth)

    assert len([r for r in await _rows(client, auth) if r["phone"] == phone]) == 1


async def test_a_number_that_is_not_a_number_is_refused(client, admin):
    _, auth = admin

    r = await client.post("/api/admin/allowed-phones", json={"phone": "4155550100"}, headers=auth)

    assert r.status_code == 400


async def test_removing_takes_the_number_off_the_list(client, admin):
    _, auth = admin
    phone = next_test_phone()
    await client.post("/api/admin/allowed-phones", json={"phone": phone}, headers=auth)

    r = await client.request("DELETE", "/api/admin/allowed-phones", json={"phone": phone}, headers=auth)

    assert r.status_code == 204
    assert await _row(client, auth, phone) is None


async def test_removing_a_number_that_was_never_there_says_so(client, admin):
    _, auth = admin

    r = await client.request(
        "DELETE", "/api/admin/allowed-phones", json={"phone": next_test_phone()}, headers=auth
    )

    assert r.status_code == 404


async def test_an_admin_cannot_remove_their_own_access(client, admin, session):
    admin_id, auth = admin
    own = await session.scalar(text("SELECT phone FROM users WHERE id = :id"), {"id": admin_id})

    r = await client.request("DELETE", "/api/admin/allowed-phones", json={"phone": own}, headers=auth)

    assert r.status_code == 409
    assert (await _row(client, auth, own))["has_access"] is True


async def test_a_removed_number_cannot_ask_for_a_code_again(client, admin):
    _, auth = admin
    phone = next_test_phone()
    await client.post("/api/admin/allowed-phones", json={"phone": phone}, headers=auth)
    await client.request("DELETE", "/api/admin/allowed-phones", json={"phone": phone}, headers=auth)

    r = await client.post("/api/auth/phone/request-code", json={"phone": phone})

    assert r.status_code == 403
