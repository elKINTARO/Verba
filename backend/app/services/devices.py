import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Device

_MAX_DEVICES_PER_USER = 10


async def register_device(
    session: AsyncSession, user_id: uuid.UUID, push_token: str, platform: str
) -> None:
    """Upsert keyed on the token: re-registering after a reinstall refreshes the
    row, and a device that changed accounts MOVES to the new user — the previous
    owner must stop receiving pushes on it."""
    stmt = (
        pg_insert(Device)
        .values(user_id=user_id, push_token=push_token, platform=platform)
        .on_conflict_do_update(
            constraint="uq_devices_push_token",
            set_={"user_id": user_id, "platform": platform, "updated_at": func.now()},
        )
    )
    await session.execute(stmt)
    stale = (
        select(Device.id)
        .where(Device.user_id == user_id)
        .order_by(Device.updated_at.desc(), Device.id.desc())
        .offset(_MAX_DEVICES_PER_USER)
        .scalar_subquery()
    )
    await session.execute(delete(Device).where(Device.id.in_(stale)))
    await session.flush()


async def unregister_device(session: AsyncSession, user_id: uuid.UUID, push_token: str) -> None:
    """Called on logout. Scoped to the caller: you can only silence your own
    registration, not knock someone else's device off push by guessing a token."""
    await session.execute(
        delete(Device).where(Device.push_token == push_token, Device.user_id == user_id)
    )
    await session.flush()


async def remove_all_devices(session: AsyncSession, user_id: uuid.UUID) -> None:
    """For "sign out everywhere": revoked sessions must stop getting pushes too."""
    await session.execute(delete(Device).where(Device.user_id == user_id))
    await session.flush()
