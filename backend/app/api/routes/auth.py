from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    get_session,
    get_sms_sender,
    rate_limit_phone_request,
    rate_limit_phone_verify,
)
from app.core.security import clear_session_cookie, create_access_token, set_session_cookie
from app.schemas.auth import PhoneAuthResponse, PhoneCodeRequest, PhoneVerifyRequest
from app.schemas.user import UserRead
from app.services import phone_auth
from app.services.sms.base import SmsSender

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/phone/request-code", status_code=204)
async def request_phone_code(
    body: PhoneCodeRequest,
    sender: SmsSender = Depends(get_sms_sender),
    session: AsyncSession = Depends(get_session),
    _: None = Depends(rate_limit_phone_request),
) -> None:
    await phone_auth.request_code(session, body.phone, sender, body.language)


@router.post("/phone/verify", response_model=PhoneAuthResponse)
async def verify_phone_code(
    body: PhoneVerifyRequest,
    response: Response,
    session: AsyncSession = Depends(get_session),
    _: None = Depends(rate_limit_phone_verify),
) -> PhoneAuthResponse:
    user, is_new = await phone_auth.verify_code(session, body.phone, body.code)
    token = create_access_token(str(user.id), user.token_version)
    set_session_cookie(response, str(user.id), user.token_version)
    return PhoneAuthResponse(
        access_token=token, user=UserRead.model_validate(user), is_new_user=is_new
    )


@router.post("/logout", status_code=204)
async def logout(response: Response) -> None:
    """Drop the session cookie. Unauthenticated on purpose: signing out must work
    even when the credential it is dropping is already expired or rejected."""
    clear_session_cookie(response)