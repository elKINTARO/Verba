import httpx
import pytest

from app.core.errors import NotFoundError
from app.services.storage.base import StorageUnavailableError
from app.services.storage.providers.memory import MemoryStore
from app.services.storage.providers.r2 import R2Store

ACCESS_KEY = "AKIAIOSFODNN7EXAMPLE"
SECRET_KEY = "wJalrXUtnFEMI/K7MDENG+bPxRfiCYEXAMPLEKEY"
BODY = b"PK\x03\x04 the bytes of a small contract"
KEY = "att/9f1c/contract.docx"


def _r2(handler) -> R2Store:
    store = R2Store("acct123", ACCESS_KEY, SECRET_KEY, "verba")
    original = httpx.AsyncClient

    class _Client(original):
        async def get(self, url, headers=None, **kwargs):
            return handler(url, headers)

    httpx.AsyncClient = _Client
    store._restore = lambda: setattr(httpx, "AsyncClient", original)
    return store


@pytest.fixture
def r2():
    made: list[R2Store] = []

    def build(handler):
        store = _r2(handler)
        made.append(store)
        return store

    yield build
    for store in made:
        store._restore()


async def test_the_memory_store_gives_back_what_it_was_given():
    store = MemoryStore()
    await store.put(KEY, BODY, "application/octet-stream")

    assert await store.get(KEY) == BODY


async def test_the_memory_store_refuses_a_key_it_never_had():
    with pytest.raises(NotFoundError):
        await MemoryStore().get("never-existed")


async def test_a_deleted_object_is_no_longer_readable():
    store = MemoryStore()
    await store.put(KEY, BODY, "application/octet-stream")
    await store.delete([KEY])

    with pytest.raises(NotFoundError):
        await store.get(KEY)


async def test_r2_gives_back_the_body_it_was_answered_with(r2):
    store = r2(lambda url, headers: httpx.Response(200, content=BODY))

    assert await store.get(KEY) == BODY


async def test_r2_signs_the_read(r2):
    seen: dict[str, str] = {}

    def handler(url, headers):
        seen.update(headers)
        return httpx.Response(200, content=BODY)

    await r2(handler).get(KEY)

    assert seen["Authorization"].startswith("AWS4-HMAC-SHA256 ")
    assert "x-amz-content-sha256" in seen


async def test_r2_says_not_found_for_an_object_that_is_gone(r2):
    store = r2(lambda url, headers: httpx.Response(404))

    with pytest.raises(NotFoundError):
        await store.get(KEY)


async def test_r2_says_unavailable_when_the_store_answers_badly(r2):
    store = r2(lambda url, headers: httpx.Response(503))

    with pytest.raises(StorageUnavailableError):
        await store.get(KEY)


async def test_r2_says_unavailable_when_the_store_cannot_be_reached(r2):
    def unreachable(url, headers):
        raise httpx.ConnectError("no route")

    with pytest.raises(StorageUnavailableError):
        await r2(unreachable).get(KEY)


async def test_a_failed_read_never_carries_the_account_id(r2):
    def unreachable(url, headers):
        raise httpx.ConnectError("failed connecting to acct123.r2.cloudflarestorage.com")

    with pytest.raises(StorageUnavailableError) as refused:
        await r2(unreachable).get(KEY)

    assert "acct123" not in str(refused.value)


async def test_both_providers_answer_a_missing_key_the_same_way(r2):
    r2_store = r2(lambda url, headers: httpx.Response(404))

    for store in (MemoryStore(), r2_store):
        with pytest.raises(NotFoundError):
            await store.get("never-existed")
