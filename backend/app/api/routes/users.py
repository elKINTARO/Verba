import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_session, rate_limit_block, rate_limit_profile_update
from app.core.fanout import post_commit_fanout
from app.models import User
from app.schemas.user import UserRead, UserSummary, UserUpdate
from app.services import attachments as attachments_service
from app.services import blocks as blocks_service
from app.services import users as users_service
from app.services.presence import REVOKED_FRAME, hub

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=UserRead)
async def read_me(current_user: User = Depends(get_current_user)) -> UserRead:
    return UserRead.model_validate(current_user)

@router.patch("/me", response_model=UserRead)
async def update_me(
    body: UserUpdate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> UserRead:
    await rate_limit_profile_update(current_user.id)
    user = await users_service.update_profile(session, current_user, body)
    return UserRead.model_validate(user)

@router.post("/me/logout-all", status_code=204)
async def logout_all_devices(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    """Every other session is told at once, not on its next revalidation.

    Bumping the token version is what actually revokes them, and the socket watcher
    would find out on its own — but only within a minute. Someone signing out
    everywhere usually believes a session is in the wrong hands, and a minute of
    that session still reading messages is a minute too many. The frame is a
    courtesy on top of the revocation, never the revocation itself: a device that
    misses it is still locked out by the version check.
    """
    await users_service.revoke_all_tokens(session, current_user)
    await session.commit()
    async with post_commit_fanout(f"session.revoked {current_user.id}"):
        await hub.send_to_users({current_user.id}, {"type": REVOKED_FRAME, "payload": {}})


@router.delete("/me", status_code=204)
async def delete_me(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    """Erase the account and everything this user authored. No undo, no grace period.

    Identity comes from the verified token, never from the body — there is no user
    id to pass here, precisely so this endpoint cannot be aimed at someone else.
    """
    user_id = current_user.id
    partners, keys = await users_service.delete_account(session, current_user)
    await session.commit()
    await attachments_service.erase_objects(keys)
    async with post_commit_fanout(f"user.deleted {user_id}"):
        await users_service.announce_account_deleted(user_id, partners)



@router.get("/me/blocked", response_model=list[UserSummary])
async def list_blocked(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[UserSummary]:
    users = await blocks_service.blocked_users(session, current_user.id)
    return [UserSummary.model_validate(u) for u in users]


@router.post("/{user_id}/block", status_code=204)
async def block_user(
    user_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    await rate_limit_block(current_user.id)
    await blocks_service.block(session, current_user.id, user_id)
    await session.commit()


@router.delete("/{user_id}/block", status_code=204)
async def unblock_user(
    user_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    await rate_limit_block(current_user.id)
    await blocks_service.unblock(session, current_user.id, user_id)
    await session.commit()
