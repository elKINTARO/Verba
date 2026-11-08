import pytest

from app.api.deps import ADMIN_MAX, get_current_admin
from app.core.errors import ForbiddenError
from app.main import app
from app.models import User
from conftest import signup

ADMIN_PREFIX = "/api/admin"


def _admin_endpoints() -> list[tuple[str, str]]:
    found = []
    for path, methods in app.openapi()["paths"].items():
        if not path.startswith(ADMIN_PREFIX):
            continue
        usable = path.replace("{phone}", "+14155550100")
        usable = "/".join("00000000-0000-0000-0000-000000000000" if p.startswith("{") else p
                          for p in usable.split("/"))
        found += [(m.upper(), usable) for m in methods]
    return found


def _user(is_admin: bool) -> User:
    return User(phone="+14155550100", display_name="T", reading_language="en", is_admin=is_admin)


async def test_a_plain_user_is_refused():
    with pytest.raises(ForbiddenError) as refused:
        await get_current_admin(_user(is_admin=False))

    assert refused.value.status == 403


async def test_an_admin_passes_through():
    user = _user(is_admin=True)

    assert await get_current_admin(user) is user


async def test_no_admin_endpoint_answers_an_ordinary_user(client):
    _, auth = await signup(client)

    answered = []
    for method, path in _admin_endpoints():
        r = await client.request(method, path, json={}, headers=auth)
        if r.status_code != 403:
            answered.append(f"{method} {path} -> {r.status_code}")

    assert answered == []


async def test_the_admin_api_has_a_ceiling(client, admin):
    _, auth = admin

    codes = [
        (await client.get("/api/admin/users", headers=auth)).status_code
        for _ in range(ADMIN_MAX + 2)
    ]

    assert 429 in codes


async def test_no_phone_number_ever_travels_in_a_url():
    admin_paths = [p for p in app.openapi()["paths"] if p.startswith(ADMIN_PREFIX)]

    assert admin_paths
    assert [p for p in admin_paths if "{phone}" in p] == []


async def test_an_ordinary_endpoint_still_answers_that_same_user(client):
    _, auth = await signup(client)

    r = await client.get("/api/users/me", headers=auth)

    assert r.status_code == 200


def _parameters_named_like_a_phone() -> list[str]:
    found = []
    for path, methods in app.openapi()["paths"].items():
        for method, operation in methods.items():
            for parameter in operation.get("parameters", []):
                if parameter.get("in") in ("path", "query") and "phone" in parameter["name"]:
                    found.append(f"{method.upper()} {path} ?{parameter['name']}")
        if "{phone" in path:
            found.append(f"path {path}")
    return found


async def test_no_phone_number_travels_in_any_url_anywhere_in_the_api():
    assert _parameters_named_like_a_phone() == []
