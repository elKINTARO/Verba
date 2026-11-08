import asyncio
import itertools
import os
import re
import uuid
from pathlib import Path
from urllib.parse import quote

from dotenv import dotenv_values

_BACKEND_DIR = Path(__file__).resolve().parents[1]
_REPO_ROOT = _BACKEND_DIR.parent


def _dev_url(name: str) -> str:
    url = os.environ.get(name) or dotenv_values(_REPO_ROOT / ".env").get(name)
    if not url:
        raise RuntimeError(f"{name} is not set — cannot derive a test target from it")
    return url


_DB_BASE, _dev_db = _dev_url("DATABASE_URL").rsplit("/", 1)
TEST_DB_NAME = _dev_db if _dev_db.endswith("_test") else f"{_dev_db}_test"
TEST_DATABASE_URL = f"{_DB_BASE}/{TEST_DB_NAME}"
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["APP_DATABASE_URL"] = TEST_DATABASE_URL

_redis_base = _dev_url("REDIS_URL").rsplit("/", 1)[0]
os.environ["REDIS_URL"] = f"{_redis_base}/1"

os.environ["ENVIRONMENT"] = "development"
os.environ["TRANSLATION_FORCE_TIER"] = ""
# Pinned off, or a repo .env with the demo bypass set would silently make every
# auth test pass against a fixed code.
os.environ["DEMO_VERIFICATION_CODE"] = ""
os.environ["STORAGE_PROVIDER"] = "memory"

import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
import redis.asyncio as aioredis  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine  # noqa: E402
from sqlalchemy.pool import NullPool  # noqa: E402

from app.api.deps import (  # noqa: E402
    get_session,
    get_sms_sender,
    rate_limit_phone_request,
    rate_limit_phone_verify,
)
from app.core.config import settings  # noqa: E402
from app.core.redis import queue_redis_client, redis_client  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User  # noqa: E402
from app.services import chat as chat_service  # noqa: E402


async def _create_database_if_missing() -> None:
    engine = create_async_engine(
        f"{_DB_BASE}/postgres", poolclass=NullPool, isolation_level="AUTOCOMMIT"
    )
    try:
        async with engine.connect() as conn:
            exists = await conn.scalar(
                text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": TEST_DB_NAME}
            )
            if not exists:
                await conn.execute(text(f'CREATE DATABASE "{TEST_DB_NAME}"'))
    finally:
        await engine.dispose()


async def _wipe() -> None:
    engine = create_async_engine(TEST_DATABASE_URL, poolclass=NullPool)
    try:
        async with engine.begin() as conn:
            tables = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
            await conn.execute(text(f"TRUNCATE TABLE {tables} CASCADE"))
    finally:
        await engine.dispose()

    flusher = aioredis.from_url(settings.redis_url)
    try:
        await flusher.flushdb()
    finally:
        await flusher.aclose()


@pytest.fixture(scope="session", autouse=True)
def test_database():
    assert settings.database_url == TEST_DATABASE_URL, "app is not pointed at the test database"
    assert settings.effective_app_database_url == TEST_DATABASE_URL, (
        "the app engine is not pointed at the test database — check APP_DATABASE_URL"
    )
    asyncio.run(_create_database_if_missing())
    command.upgrade(Config(str(_BACKEND_DIR / "alembic.ini")), "head")
    asyncio.run(_wipe())
    yield


@pytest_asyncio.fixture(autouse=True)
async def fresh_db_pool():
    yield
    from app.db.session import engine

    await engine.dispose()


@pytest.fixture(autouse=True)
def fresh_redis_pool():
    """Both clients: each test gets its own event loop, and a pooled connection
    bound to the previous one fails with "Event loop is closed" the moment it is
    reused. Only the shared client was reset, so any test that made a blocking
    call passed alone and failed in company."""
    for client in (redis_client, queue_redis_client):
        client.connection_pool.reset()
    yield
    for client in (redis_client, queue_redis_client):
        client.connection_pool.reset()


@pytest_asyncio.fixture
async def session():
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as s:
        try:
            yield s
        finally:
            await s.rollback()
    await engine.dispose()


@pytest_asyncio.fixture
async def client(session):
    async def _use_test_session():
        yield session

    app.dependency_overrides[get_session] = _use_test_session
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


class _CaptureSender:
    """Reads the code back out of the SMS the app just sent. Signing a test user
    in has to go through the real flow now — there is no second way in to take."""

    def __init__(self):
        self.messages: list[tuple[str, str]] = []

    async def send(self, phone: str, message: str) -> None:
        self.messages.append((phone, message))

    def last_code(self) -> str:
        return re.search(r"\d{4,8}", self.messages[-1][1]).group()


sms_capture = _CaptureSender()

_phone_numbers = itertools.count(1)


def tiny_jpeg(size=(8, 8)) -> bytes:
    from io import BytesIO

    from PIL import Image

    buffer = BytesIO()
    Image.new("RGB", size, (10, 120, 200)).save(buffer, format="JPEG")
    return buffer.getvalue()


def tiny_m4a(size: int = 2048) -> bytes:
    header = b"\x00\x00\x00\x18ftypM4A \x00\x00\x02\x00M4A mp42"
    return header + b"\x00" * (size - len(header))


def tiny_webm(size: int = 2048) -> bytes:
    header = b"\x1a\x45\xdf\xa3\xa3\x42\x82\x04webm"
    return header + b"\x00" * (size - len(header))


def next_test_phone() -> str:
    """Unique per process: the sync API modules commit their users, so a repeated
    number would silently hand two tests the same account. +38098 is reserved for
    this helper — a test that writes its own User picks a different prefix, or the
    two collide on the unique index."""
    return f"+38098{next(_phone_numbers):07d}"


@pytest.fixture(autouse=True)
def a_document_budget_nobody_reaches(monkeypatch):
    """Lift the company's daily document budget out of every test's way.

    It is a sum over the whole table, not something a test owns, so any test that
    leaves a finished translation behind spends it for everybody who runs later —
    measured at $25 against a $10 ceiling by the time the suite is two thirds through,
    from the rows the usage screen's tests seed. Tests about the budget set their own
    ceiling relative to what the day already holds.
    """
    monkeypatch.setattr(settings, "document_daily_budget_usd", 1_000_000.0)


@pytest.fixture(autouse=True)
def capture_sms():
    app.dependency_overrides[get_sms_sender] = lambda: sms_capture
    app.dependency_overrides[rate_limit_phone_request] = lambda: None
    app.dependency_overrides[rate_limit_phone_verify] = lambda: None
    yield sms_capture
    for dep in (get_sms_sender, rate_limit_phone_request, rate_limit_phone_verify):
        app.dependency_overrides.pop(dep, None)


async def allow_phone(phone: str) -> None:
    """Put a number on the allow-list, the way an admin would before someone joins.

    Sign-up goes through the real endpoints, and since the gate landed those refuse a
    number nobody listed — so every helper that creates a test user has to do this
    first. That is not test scaffolding working around the feature; it is the feature.

    Its own engine, NullPool, like `_wipe` above: the sync helper reaches this through
    `asyncio.run`, and a pooled connection opened on one event loop cannot be reused on
    another — asyncpg says so by raising "attached to a different loop".
    """
    engine = create_async_engine(TEST_DATABASE_URL, poolclass=NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                text("INSERT INTO allowed_phones (phone) VALUES (:phone) ON CONFLICT DO NOTHING"),
                {"phone": phone},
            )
    finally:
        await engine.dispose()


def allow_phone_sync(phone: str) -> None:
    """For the modules driving a synchronous TestClient."""
    asyncio.run(allow_phone(phone))


async def is_listed_elsewhere(phone: str) -> bool:
    """Is this number on the list *as far as another connection can see*.

    A separate connection, so it sees only committed data. That is the whole point:
    it is how a test can tell "changed and committed" from "changed inside a
    transaction that has not finished" — which is what atomicity means and what the
    request's own session cannot answer about itself.
    """
    engine = create_async_engine(TEST_DATABASE_URL, poolclass=NullPool)
    try:
        async with engine.connect() as conn:
            found = await conn.scalar(
                text("SELECT 1 FROM allowed_phones WHERE phone = :phone"), {"phone": phone}
            )
    finally:
        await engine.dispose()
    return found is not None


def forget_what_orm_remembers(session) -> None:
    """Call after changing a row with raw SQL that the app will then read.

    Requests in tests share one session, and it keeps every object it has loaded.
    `expire_on_commit=False` (production's setting, kept here so post-commit reads
    behave the same) means a commit does not drop those either — so a raw UPDATE
    changes the row while `session.get()` keeps answering from memory.

    This was intermittent rather than broken, which is worse: the identity map holds
    weak references, so whether the stale object survived to the next request came
    down to garbage collection. A fixture that grants admin rights passed most runs
    and failed a few.
    """
    session.expire_all()


@pytest_asyncio.fixture
async def admin(client, session):
    """A signed-in administrator: (user id, auth header).

    `is_admin` is set straight in the database on purpose. The endpoint that grants
    it is itself an admin endpoint, so bootstrapping through the API is impossible —
    which is the same reason production needs `scripts/make-admin.sql`.
    """
    user_id, auth = await signup(client, "Boss")
    await session.execute(text("UPDATE users SET is_admin = true WHERE id = :id"), {"id": user_id})
    await session.commit()
    forget_what_orm_remembers(session)
    return user_id, auth


async def signup(client, display_name: str = "Tester") -> tuple[str, dict[str, str]]:
    """A user id and their auth header. Phone sign-up leaves the name blank, and a
    blank name hides a person from the number lookup — so it is filled in here."""
    phone = next_test_phone()
    await allow_phone(phone)
    await client.post("/api/auth/phone/request-code", json={"phone": phone})
    body = (
        await client.post(
            "/api/auth/phone/verify", json={"phone": phone, "code": sms_capture.last_code()}
        )
    ).json()
    auth = {"Authorization": f"Bearer {body['access_token']}"}
    await client.patch("/api/users/me", json={"display_name": display_name}, headers=auth)
    return body["user"]["id"], auth


def signup_sync(client, display_name: str = "Tester") -> tuple[str, str]:
    """Same, for the modules driving a synchronous TestClient. Returns (token, id)."""
    phone = next_test_phone()
    asyncio.run(allow_phone(phone))
    client.post("/api/auth/phone/request-code", json={"phone": phone})
    body = client.post(
        "/api/auth/phone/verify", json={"phone": phone, "code": sms_capture.last_code()}
    ).json()
    token = body["access_token"]
    client.patch(
        "/api/users/me",
        json={"display_name": display_name},
        headers={"Authorization": f"Bearer {token}"},
    )
    return token, body["user"]["id"]


async def settle(hub) -> None:
    """Wait until every socket's writer has sent what was queued for it.

    Delivery no longer finishes inside `_deliver_local` — each socket has a queue and a
    task of its own, so the fanout never waits on a slow reader. A test that asserts
    what a socket received has to let those writers run first.
    """
    await asyncio.gather(*(queue.join() for queue, _ in list(hub._outboxes.values())))


@pytest_asyncio.fixture
async def scene(client, session):
    sender_id, sender = await signup(client, "Olena")
    reader_id, reader = await signup(client, "Pierre")
    chat_id = (await client.post("/api/chats", json={"user_id": reader_id}, headers=sender)).json()[
        "id"
    ]
    uploaded = await client.post(
        "/api/attachments",
        content=tiny_m4a(),
        headers={
            **sender,
            "content-type": "audio/mp4",
            "x-file-name": quote("voice.m4a"),
            "x-audio-duration-ms": "23400",
        },
    )
    attachment_id = uuid.UUID(uploaded.json()["id"])
    message = await chat_service.send_message(
        session,
        await session.get(User, uuid.UUID(sender_id)),
        uuid.UUID(chat_id),
        "",
        "uk",
        attachment_id=attachment_id,
    )
    await session.commit()
    return dict(
        chat_id=chat_id,
        message_id=message.id,
        attachment_id=attachment_id,
        sender_id=sender_id,
        sender=sender,
        reader_id=reader_id,
        reader=reader,
    )
