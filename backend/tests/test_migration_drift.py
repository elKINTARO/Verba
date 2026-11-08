import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy.ext.asyncio import create_async_engine

import app.models  # noqa: F401  (imported for its side effect: filling Base.metadata)
from app.db.base import Base

from conftest import TEST_DATABASE_URL


async def _erase_recordings() -> None:
    engine = create_async_engine(TEST_DATABASE_URL)
    try:
        async with engine.begin() as conn:
            await conn.exec_driver_sql("DELETE FROM attachments WHERE kind = 'audio'")
    finally:
        await engine.dispose()


async def test_the_models_and_the_migrations_agree():
    engine = create_async_engine(TEST_DATABASE_URL)
    try:
        async with engine.connect() as conn:
            differences = await conn.run_sync(
                lambda sync_conn: compare_metadata(
                    MigrationContext.configure(sync_conn), Base.metadata
                )
            )
    finally:
        await engine.dispose()

    assert differences == [], (
        "the models and the migrated schema have drifted; "
        "`alembic revision --autogenerate` would emit exactly this: " + repr(differences)
    )


async def test_every_foreign_key_has_an_index_that_leads_with_it():
    engine = create_async_engine(TEST_DATABASE_URL)
    try:
        async with engine.connect() as conn:
            unindexed = (
                await conn.exec_driver_sql(
                    """
                    SELECT c.conrelid::regclass::text || '.' || a.attname
                    FROM pg_constraint c
                    JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = c.conkey[1]
                    WHERE c.contype = 'f'
                      AND NOT EXISTS (
                        SELECT 1 FROM pg_index i
                        WHERE i.indrelid = c.conrelid
                          AND (i.indkey::int2[])[0:array_length(c.conkey, 1) - 1] = c.conkey
                      )
                    ORDER BY 1
                    """
                )
            ).scalars().all()
    finally:
        await engine.dispose()

    assert unindexed == [], (
        "deleting the referenced row scans these tables in full, under lock: " + repr(unindexed)
    )


async def test_a_migration_gives_up_on_a_lock_instead_of_queueing_the_app_behind_it():
    import asyncio

    from alembic import command
    from alembic.config import Config
    from sqlalchemy.exc import DBAPIError

    from conftest import _BACKEND_DIR

    holder = create_async_engine(TEST_DATABASE_URL)
    try:
        async with holder.connect() as conn:
            await conn.exec_driver_sql("LOCK TABLE alembic_version IN ACCESS EXCLUSIVE MODE")
            config = Config(str(_BACKEND_DIR / "alembic.ini"))
            try:
                await asyncio.wait_for(asyncio.to_thread(command.current, config), timeout=15)
            except DBAPIError as exc:
                assert "lock timeout" in str(exc)
            else:
                raise AssertionError("the migration read a table somebody holds locked")
            finally:
                await conn.rollback()
    finally:
        await holder.dispose()


async def test_the_newest_migration_comes_down_and_goes_back_up_cleanly():
    import asyncio

    from alembic import command
    from alembic.config import Config

    from conftest import _BACKEND_DIR

    config = Config(str(_BACKEND_DIR / "alembic.ini"))
    await _erase_recordings()
    await asyncio.to_thread(command.downgrade, config, "-1")
    await asyncio.to_thread(command.upgrade, config, "head")

    engine = create_async_engine(TEST_DATABASE_URL)
    try:
        async with engine.connect() as conn:
            differences = await conn.run_sync(
                lambda sync_conn: compare_metadata(
                    MigrationContext.configure(sync_conn), Base.metadata
                )
            )
    finally:
        await engine.dispose()

    assert differences == [], "a round trip left the schema different: " + repr(differences)


async def test_migration_0037_will_not_come_down_over_recordings(client):
    import asyncio
    from urllib.parse import quote

    from alembic import command
    from alembic.config import Config

    from conftest import _BACKEND_DIR, signup, tiny_m4a

    _, headers = await signup(client)
    await client.post(
        "/api/attachments",
        content=tiny_m4a(),
        headers={
            **headers,
            "content-type": "audio/mp4",
            "x-file-name": quote("voice.m4a"),
            "x-audio-duration-ms": "1000",
        },
    )
    config = Config(str(_BACKEND_DIR / "alembic.ini"))

    try:
        with pytest.raises(Exception, match="voice recordings exist"):
            await asyncio.to_thread(command.downgrade, config, "0036")
    finally:
        await _erase_recordings()
        await asyncio.to_thread(command.upgrade, config, "head")
