import uuid

import jwt
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AccountBannedError
from app.core.security import decode_access_token
from app.models import User


async def authenticate_token(session: AsyncSession, token: str | None) -> User | None:
    if not token:
        return None
    try:
        payload = decode_access_token(token)
        user_id = uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, ValueError, KeyError):
        return None
    user = await session.get(User, user_id)
    if user is None:
        return None
    if user.banned_at is not None:
        raise AccountBannedError("this account is banned")
    if payload.get("ver") != user.token_version:
        return None
    return user
