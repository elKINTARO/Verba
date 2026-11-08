import uuid

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    get_current_user,
    get_object_store,
    get_session,
    rate_limit_attachment_fetch,
    rate_limit_attachment_upload,
    rate_limit_document_translation,
)
from app.models import User
from app.schemas.attachment import AttachmentRead, DocumentTranslationRead
from app.services import attachments as attachments_service
from app.services.documents import ordering
from app.services.storage.base import ObjectStore

router = APIRouter(prefix="/attachments", tags=["attachments"])

FILE_NAME_HEADER = "x-file-name"
AUDIO_DURATION_HEADER = "x-audio-duration-ms"


@router.post("", response_model=AttachmentRead, status_code=201)
async def upload_attachment(
    request: Request,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
    store: ObjectStore = Depends(get_object_store),
) -> AttachmentRead:
    """Accept a file as the raw request body and hand back an id.

    Raw rather than multipart, and not for want of a form parser: `Content-Length` is
    then the file's own size rather than the size of a form around it, so an oversized
    upload is refused from the header before any of it is read. With multipart the
    body must be parsed to be understood, which means receiving it first. It also
    keeps `python-multipart` out of the dependency list for a request that carries
    exactly one thing.

    The file's own type goes in `Content-Type`, its name percent-encoded in
    `X-File-Name` — headers are latin-1, and most real file names here are not. A
    voice recording also states its length in `X-Audio-Duration-Ms`; for anything
    else that header is ignored.

    The attachment belongs to no message yet. Sending is a separate step over the
    socket, so a slow upload never holds up the conversation and a cancelled one
    costs nothing but a row the reaper will collect.
    """
    await rate_limit_attachment_upload(current_user.id)
    attachment = await attachments_service.store_upload(
        session,
        store,
        current_user,
        content_type=request.headers.get("content-type"),
        file_name=request.headers.get(FILE_NAME_HEADER),
        chunks=request.stream(),
        content_length=request.headers.get("content-length"),
        audio_duration_ms=request.headers.get(AUDIO_DURATION_HEADER),
    )
    return AttachmentRead.model_validate(attachment)


@router.get("/{attachment_id}")
async def fetch_attachment(
    attachment_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
    store: ObjectStore = Depends(get_object_store),
) -> RedirectResponse:
    """Check who is asking, then send them straight to the store.

    The bytes never pass through here. An image in a chat is fetched again on every
    scroll, and that is exactly the traffic worth keeping off our own service — the
    store charges nothing for it and we would.

    `no-store` because the redirect is only true for as long as the link it points
    at: a cached 302 would outlive its own signature and send someone to a dead URL.
    """
    await rate_limit_attachment_fetch(current_user.id)
    url = await attachments_service.signed_link(session, store, current_user, attachment_id)
    return RedirectResponse(url, status_code=302, headers={"Cache-Control": "no-store"})


@router.post(
    "/{attachment_id}/translate", response_model=DocumentTranslationRead, status_code=202
)
async def translate_attachment(
    attachment_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> DocumentTranslationRead:
    """Ask for this document in the caller's own reading language.

    No body at all. The only thing that could be in one is the language, and the
    language comes from the account behind the token — a document translated into a
    language the request named would be a document somebody else can order on your
    behalf, and this is the one request in the app that costs real money.

    202 rather than 200 because the answer is not the file: what comes back is where
    the order stands, which may already be `done` if another reader of the same
    language got there first.
    """
    await rate_limit_document_translation(current_user.id)
    row = await ordering.request_translation(session, current_user, attachment_id)
    return DocumentTranslationRead.model_validate(row)


@router.get("/{attachment_id}/translated")
async def fetch_translation(
    attachment_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
    store: ObjectStore = Depends(get_object_store),
) -> RedirectResponse:
    """Send the caller to this file in their own reading language.

    No parameters, and the language is not one of them — see `translated_link`. It
    used to be, and the pair of answers it gave back ("no such translation" against
    "still being made") let anyone in a chat work out which languages their colleagues
    read, which is the one thing the bubble payload is careful not to say.

    Rate limited alongside plain fetches rather than alongside ordering: this costs
    a signature and nothing else, exactly like fetching the original, while the button
    next to it is the one that spends money.
    """
    await rate_limit_attachment_fetch(current_user.id)
    url = await ordering.translated_link(session, store, current_user, attachment_id)
    return RedirectResponse(url, status_code=302, headers={"Cache-Control": "no-store"})
