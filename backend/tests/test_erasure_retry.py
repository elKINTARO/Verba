import asyncio
import datetime as dt
import uuid

import pytest

from app.core.redis import redis_client
from app.models import Attachment, User
from app.services import attachments
from app.services.storage.base import StorageUnavailableError
from app.services.storage.factory import object_store


@pytest.fixture(autouse=True)
async def nothing_pending():
    await redis_client.delete(attachments.PENDING_ERASURES)
    yield
    await redis_client.delete(attachments.PENDING_ERASURES)


async def _refuse(keys):
    raise StorageUnavailableError("not now")


async def _pending() -> set[str]:
    return set(await redis_client.smembers(attachments.PENDING_ERASURES))


async def _stored(key: str) -> str:
    await object_store().put(key, b"bytes", "image/jpeg")
    return key


async def test_bytes_the_store_refused_are_kept_and_erased_next_round(monkeypatch):
    key = await _stored(f"att/{uuid.uuid4()}/{uuid.uuid4().hex}.jpg")
    store = object_store()
    monkeypatch.setattr(store, "delete", _refuse)

    await attachments.erase_objects([key])

    assert await _pending() == {key}
    monkeypatch.undo()
    assert await attachments.retry_erasures(store) == 1
    assert key not in store.objects
    assert await _pending() == set()


async def test_a_second_refusal_keeps_every_key(monkeypatch):
    keys = [f"att/{uuid.uuid4()}/{n}.jpg" for n in range(3)]
    await redis_client.sadd(attachments.PENDING_ERASURES, *keys)
    store = object_store()
    monkeypatch.setattr(store, "delete", _refuse)

    with pytest.raises(StorageUnavailableError):
        await attachments.retry_erasures(store)

    assert await _pending() == set(keys)


async def test_nothing_pending_asks_the_store_for_nothing(monkeypatch):
    store = object_store()
    monkeypatch.setattr(store, "delete", _refuse)

    assert await attachments.retry_erasures(store) == 0


async def test_the_reaper_does_not_lose_what_the_store_refused(session, monkeypatch):
    owner = User(display_name="Owner", reading_language="en")
    session.add(owner)
    await session.flush()
    key = await _stored(f"att/{owner.id}/{uuid.uuid4().hex}.jpg")
    session.add(Attachment(
        owner_id=owner.id, kind="image", storage_key=key, file_name="photo.jpg",
        content_type="image/jpeg", size_bytes=5,
        created_at=dt.datetime.now(dt.UTC) - attachments.ORPHAN_MAX_AGE - dt.timedelta(hours=1),
    ))
    await session.flush()
    store = object_store()
    monkeypatch.setattr(store, "delete", _refuse)

    assert await attachments.reap_orphans(session, store) == 1

    assert key in await _pending()


async def test_a_redis_that_refuses_as_well_does_not_turn_a_deletion_into_an_error(
    monkeypatch, caplog
):
    store = object_store()
    monkeypatch.setattr(store, "delete", _refuse)

    async def redis_down(*args, **kwargs):
        raise ConnectionError("redis went away")

    monkeypatch.setattr(redis_client, "sadd", redis_down)

    await attachments.erase_objects(["att/x/y.jpg"])

    assert "could not keep 1 stored object(s) to retry" in caplog.text


async def test_the_hourly_round_retries_what_is_pending(monkeypatch):
    key = await _stored(f"att/{uuid.uuid4()}/{uuid.uuid4().hex}.jpg")
    await redis_client.sadd(attachments.PENDING_ERASURES, key)
    rounds = {"n": 0}

    class _Stop(Exception):
        pass

    async def one_round(seconds):
        rounds["n"] += 1
        if rounds["n"] > 1:
            raise _Stop

    monkeypatch.setattr(attachments.asyncio, "sleep", one_round)

    with pytest.raises(_Stop):
        await attachments.reap_orphan_attachments()

    assert key not in object_store().objects
    assert await _pending() == set()
