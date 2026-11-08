from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_session
from app.models import User
from app.schemas.device import DeviceRegister, DeviceUnregister
from app.services import devices as devices_service

router = APIRouter(prefix="/devices", tags=["devices"])


@router.post("", status_code=204)
async def register_device(
    body: DeviceRegister,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    await devices_service.register_device(
        session, current_user.id, body.push_token, body.platform
    )
    await session.commit()


@router.delete("", status_code=204)
async def unregister_device(
    body: DeviceUnregister,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    """Logout unhooks the device — a signed-out phone must not keep buzzing.

    The token travels in the body, not the path: a path token lands in every proxy
    access log, and a push token is a routable credential.
    """
    await devices_service.unregister_device(session, current_user.id, body.push_token)
    await session.commit()
