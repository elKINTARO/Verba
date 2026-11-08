import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_session, rate_limit_voice_text
from app.models import User
from app.schemas.voice import VoiceTextRead
from app.services import voice as voice_service

router = APIRouter(prefix="/chats", tags=["voice"])


@router.post(
    "/{chat_id}/messages/{message_id}/voice-text", response_model=VoiceTextRead, status_code=202
)
async def request_voice_text(
    chat_id: uuid.UUID,
    message_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> VoiceTextRead:
    """Ask for the words of a voice message, in a form that costs money only once.

    No body: there is nothing in it that could be trusted. The reader is the account
    behind the token, and the language the words come back in is that account's own,
    never one the request names.

    202 rather than 200 because the answer is not always the words: it is where the
    order stands, which may already be `done` if another reader got there first. The
    words themselves arrive over the socket when they are ready.
    """
    await rate_limit_voice_text(current_user.id)
    row = await voice_service.request_voice_text(session, current_user, chat_id, message_id)
    return VoiceTextRead.model_validate(row)
