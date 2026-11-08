import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_session, rate_limit_translation_report
from app.models import User
from app.schemas.message import TranslationReportRequest
from app.services import translation_reports

router = APIRouter(prefix="/messages", tags=["messages"])


@router.post("/{message_id}/translation-report", status_code=204)
async def report_translation(
    message_id: uuid.UUID,
    body: TranslationReportRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    """Tell us the translation of this message is wrong.

    No chat id in the path although every other message route has one: the chat is
    not needed to decide this. Membership is checked through the message itself, so a
    chat id here would be one more client-supplied value that has to agree with the
    message or be refused — a check that can only ever fail for a caller who is
    already refused on other grounds.
    """
    await rate_limit_translation_report(current_user.id)
    await translation_reports.report(session, current_user, message_id, body.comment)
