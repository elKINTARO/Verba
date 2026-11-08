import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_session, rate_limit_content_report
from app.models import User
from app.schemas.content_report import ContentReportRequest
from app.services import content_reports, push

router = APIRouter(prefix="/chats", tags=["chats"])


@router.post("/{chat_id}/messages/{message_id}/report-content", status_code=204)
async def report_content(
    chat_id: uuid.UUID,
    message_id: uuid.UUID,
    body: ContentReportRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    """Tell the administrators this message is abusive.

    Committed before the push goes out, so the administrator who taps it finds the
    report already in the queue.
    """
    await rate_limit_content_report(current_user.id)
    created = await content_reports.report(
        session, current_user, chat_id, message_id, body.reason, body.comment
    )
    await session.commit()
    if created:
        push.notify_admins_later()
