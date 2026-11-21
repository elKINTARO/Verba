import logging
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    get_current_user,
    get_session,
    rate_limit_edit,
    rate_limit_history,
    rate_limit_open_chat,
    rate_limit_search,
    rate_limit_translation_preview,
    rate_limit_translation_request,
)
from app.core.fanout import post_commit_fanout
from app.models import User
from app.services.presence import hub
from app.schemas.attachment import AttachmentRead, DocumentTranslationRead
from app.schemas.chat import (
    AddMembersRequest,
    ChatArchiveUpdate,
    ChatPinUpdate,
    ChatRead,
    ChatTranslationUpdate,
    CreateGroupRequest,
    GroupTitleUpdate,
    LastMessage,
    OpenChatRequest,
    StylePreferenceUpdate,
)
from app.schemas.message import (
    ChatEventRead,
    EditMessageRequest,
    MessageHit,
    MessagePage,
    MessageRead,
    ReactionRead,
    SearchResults,
    TranslationPreviewRead,
    TranslationPreviewRequest,
)
from app.schemas.user import UserSummary
from app.schemas.voice import VoiceTextRead
from app.services import attachments as attachments_service
from app.services import documents
from app.services import chat as chat_service
from app.services import reactions as reaction_service
from app.services import search as search_service
from app.services.translation import preview as preview_service
from app.services.translation.detect import detect_language
from app.services.translation.preview import preview_provider
from app.core.errors import AppError

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/chats", tags=["chats"])


def _attachment_read(attachment, translations: dict, transcripts: dict) -> AttachmentRead | None:
    """`model_copy` does not validate, so the ORM row is converted here rather than
    left for FastAPI to notice on the way out.

    The translation is looked up rather than read off the attachment, because it is a
    different row in a different table and belongs to the person asking. Passing the
    whole page's worth in means the caller had to fetch it in one go, which is the
    only way this stays one query instead of one per bubble."""
    if attachment is None:
        return None
    found = translations.get(attachment.id)
    spoken = transcripts.get(attachment.id)
    return AttachmentRead.model_validate(attachment).model_copy(
        update={
            "translation": DocumentTranslationRead.model_validate(found) if found else None,
            "transcript": VoiceTextRead.model_validate(spoken) if spoken else None,
        }
    )


async def _files_on(session: AsyncSession, message_ids: list, reader: User):
    """The files on these messages, their translations and the words of the recordings,
    for this reader. Three queries.

    Three, and not three per message. Both halves are fetched for the whole page at once,
    and they are fetched together here so that no caller can remember one and forget
    the other."""
    files = await attachments_service.attachments_for(session, message_ids)
    translations = await attachments_service.translations_for(
        session,
        [f.id for f in files.values() if documents.translatable(f.content_type)],
        reader.reading_language,
    )
    transcripts = await attachments_service.transcripts_for(session, files.values(), reader.id)
    return files, translations, transcripts


async def _to_chat_reads(
    session: AsyncSession, items: list[dict], reader: User
) -> list[ChatRead]:
    """Chat rows with the file and the reader's translation on each one's last message.

    A query for the lot of each, never one per chat."""
    last_ids = [i["last_message"].id for i in items if i["last_message"]]
    files, translations, transcripts = await _files_on(session, last_ids, reader)
    texts = await chat_service.translations_for(
        session, last_ids, reader.reading_language, reader.id
    )
    return [_to_chat_read(i, files, translations, transcripts, texts) for i in items]


async def _one_chat_read(session: AsyncSession, item: dict, reader: User) -> ChatRead:
    return (await _to_chat_reads(session, [item], reader))[0]


def _to_event_read(event, actor_name: str, target_name: str | None) -> ChatEventRead:
    return ChatEventRead.model_validate(event).model_copy(
        update={"actor_name": actor_name, "target_name": target_name}
    )


def _to_chat_read(
    item: dict, files: dict, translations: dict, transcripts: dict, texts: dict
) -> ChatRead:
    last = item["last_message"]
    chat = item["chat"]
    return ChatRead(
        id=chat.id,
        type=chat.type,
        title=chat.title,
        participants=[UserSummary.model_validate(u) for u in item["participants"]],
        last_message=(
            LastMessage.model_validate(last).model_copy(
                update={
                    "attachment": _attachment_read(files.get(last.id), translations, transcripts),
                    "translated_text": texts.get(last.id),
                }
            )
            if last
            else None
        ),
        unread_count=item["unread_count"],
        style_preference=item["style_preference"],
        realtime_translation_enabled=item["realtime_translation_enabled"],
        pinned=item.get("pinned_at") is not None,
        archived=item.get("archived_at") is not None,
        others_read_at=item.get("others_read_at"),
        blocked_by_me=item.get("blocked_by_me", False),
        created_at=chat.created_at,
    )


@router.post("", response_model=ChatRead, status_code=201)
async def open_chat(
    body: OpenChatRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> ChatRead:
    await rate_limit_open_chat(current_user.id)
    chat, created = await chat_service.open_direct_chat(session, current_user, body.user_id)
    item = await chat_service.get_chat_item(session, chat.id, current_user.id)
    await session.commit()
    if created:
        async with post_commit_fanout(f"chat.created {chat.id}"):
            await chat_service.announce_chat_opened(session, chat.id)
    return await _one_chat_read(session, item, current_user)


async def _notify_members(chat_id: uuid.UUID, user_ids: set[uuid.UUID], frame_type: str) -> None:
    if not user_ids:
        return
    await hub.send_to_users(
        user_ids, {"type": frame_type, "payload": {"chat_id": str(chat_id)}}
    )


@router.post("/group", response_model=ChatRead, status_code=201)
async def create_group(
    body: CreateGroupRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> ChatRead:
    await rate_limit_open_chat(current_user.id)
    chat = await chat_service.create_group_chat(
        session, current_user, set(body.user_ids), body.title
    )
    item = await chat_service.get_chat_item(session, chat.id, current_user.id)
    await session.commit()
    async with post_commit_fanout(f"chat.created {chat.id}"):
        await chat_service.announce_chat_opened(session, chat.id)
    return await _one_chat_read(session, item, current_user)


@router.post("/{chat_id}/members", response_model=ChatRead, status_code=201)
async def add_members(
    chat_id: uuid.UUID,
    body: AddMembersRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> ChatRead:
    await rate_limit_open_chat(current_user.id)
    added, events = await chat_service.add_group_members(
        session, chat_id, current_user.id, set(body.user_ids)
    )
    item = await chat_service.get_chat_item(session, chat_id, current_user.id)
    everyone = await chat_service.chat_member_ids(session, chat_id)
    names = {u.id: u.display_name for u in item["participants"]}
    await session.commit()
    async with post_commit_fanout(f"chat.members added {chat_id}"):
        await _notify_members(chat_id, added, "chat.created")
        await _notify_members(chat_id, everyone - added, "chat.updated")
        for event in events:
            await hub.send_to_users(
                everyone,
                chat_service.chat_event_frame(
                    event, current_user.display_name, names.get(event.target_id)
                ),
            )
    return await _one_chat_read(session, item, current_user)


@router.delete("/{chat_id}/members/{member_id}", status_code=204)
async def remove_member(
    chat_id: uuid.UUID,
    member_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    """Passing your own id is how you leave the group."""
    remaining = await chat_service.chat_member_ids(session, chat_id)
    target_name = await chat_service.member_display_name(session, member_id)
    chat_gone, event, keys = await chat_service.remove_group_member(
        session, chat_id, current_user.id, member_id
    )
    await session.commit()
    await attachments_service.erase_objects(keys)
    async with post_commit_fanout(f"chat.members removed {chat_id}"):
        await _notify_members(chat_id, {member_id}, "chat.deleted")
        if chat_gone:
            return
        left = remaining - {member_id}
        await _notify_members(chat_id, left, "chat.updated")
        if event is not None:
            await hub.send_to_users(
                left,
                chat_service.chat_event_frame(event, current_user.display_name, target_name),
            )


@router.patch("/{chat_id}/title", response_model=ChatRead)
async def rename_group(
    chat_id: uuid.UUID,
    body: GroupTitleUpdate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> ChatRead:
    _, event = await chat_service.rename_group(session, chat_id, current_user.id, body.title)
    item = await chat_service.get_chat_item(session, chat_id, current_user.id)
    everyone = await chat_service.chat_member_ids(session, chat_id)
    await session.commit()
    async with post_commit_fanout(f"chat.renamed {chat_id}"):
        await _notify_members(chat_id, everyone, "chat.updated")
        if event is not None:
            await hub.send_to_users(
                everyone, chat_service.chat_event_frame(event, current_user.display_name)
            )
    return await _one_chat_read(session, item, current_user)


@router.get("", response_model=list[ChatRead])
async def list_chats(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[ChatRead]:
    await rate_limit_history(current_user.id)
    items = await chat_service.list_chats(session, current_user.id)
    return await _to_chat_reads(session, items, current_user)


@router.get("/search", response_model=SearchResults)
async def search_messages(
    q: str = Query(min_length=search_service.MIN_QUERY, max_length=200),
    limit: int = Query(default=search_service.MAX_HITS, ge=1, le=search_service.MAX_HITS),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> SearchResults:
    await rate_limit_search(current_user.id)
    hits, truncated = await search_service.search_messages(
        session, current_user.id, q, current_user.reading_language, limit
    )
    return SearchResults(
        truncated=truncated,
        messages=[
            MessageHit(
                message_id=m.id,
                chat_id=m.chat_id,
                sender_id=m.sender_id,
                text=text,
                created_at=m.created_at,
            )
            for m, text in hits
        ]
    )


@router.get("/{chat_id}/messages", response_model=MessagePage)
async def list_messages(
    chat_id: uuid.UUID,
    cursor: str | None = None,
    limit: int = Query(default=30, ge=1, le=100),
    around: uuid.UUID | None = None,
    after: str | None = None,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> MessagePage:
    await rate_limit_history(current_user.id)
    items, events, next_cursor, prev_cursor = await chat_service.list_messages(
        session,
        chat_id,
        current_user.id,
        current_user.reading_language,
        cursor,
        limit,
        around,
        after,
    )
    blocked = await chat_service.blocked_partner(session, chat_id, current_user.id)
    reactions = await reaction_service.summarise(
        session, [m.id for m, _, _ in items], {blocked} if blocked else ()
    )
    senders = await chat_service.message_senders(session, {m.sender_id for m, _, _ in items})
    files, translations, transcripts = await _files_on(
        session, [m.id for m, _, _ in items], current_user
    )
    return MessagePage(
        messages=[
            MessageRead.model_validate(m).model_copy(
                update={
                    "translated_text": translated,
                    "translation_pending": pending,
                    "reactions": [ReactionRead(**g) for g in reactions.get(m.id, [])],
                    "attachment": _attachment_read(files.get(m.id), translations, transcripts),
                }
            )
            for m, translated, pending in items
        ],
        events=[_to_event_read(ev, actor, target) for ev, actor, target in events],
        senders=[UserSummary.model_validate(u) for u in senders],
        next_cursor=next_cursor,
        prev_cursor=prev_cursor,
    )


@router.patch("/{chat_id}/messages/{message_id}", response_model=MessageRead)
async def edit_message(
    chat_id: uuid.UUID,
    message_id: uuid.UUID,
    body: EditMessageRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> MessageRead:
    await rate_limit_edit(current_user.id)
    source_lang = await detect_language(
        body.text, current_user.reading_language, current_user.understood_languages or ()
    )
    message = await chat_service.edit_message(
        session, chat_id, current_user.id, message_id, body.text, source_lang
    )
    await session.commit()

    member_ids = await chat_service.readers_of(session, message)
    async with post_commit_fanout(f"message.edited {message.id}"):
        await hub.send_to_users(
            member_ids,
            {
                "type": "message.edited",
                "payload": {
                    "message_id": str(message.id),
                    "chat_id": str(chat_id),
                    "text": message.original_text,
                    "source_lang": message.source_lang,
                    "edited_at": message.edited_at.isoformat() if message.edited_at else None,
                },
            },
        )
    files, translations, transcripts = await _files_on(session, [message.id], current_user)
    return MessageRead.model_validate(message).model_copy(
        update={
            "translated_text": None,
            "translation_pending": bool(message.original_text),
            "reactions": [],
            "attachment": _attachment_read(files.get(message.id), translations, transcripts),
        }
    )


@router.delete("/{chat_id}/messages/{message_id}", status_code=204)
async def delete_message(
    chat_id: uuid.UUID,
    message_id: uuid.UUID,
    scope: Literal["me", "everyone"] = Query(default="me"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    message, keys = await chat_service.delete_message(
        session, chat_id, current_user.id, message_id, scope
    )
    await session.commit()
    await attachments_service.erase_objects(keys)
    if scope == "everyone":
        async with post_commit_fanout(f"message.deleted {message.id}"):
            await chat_service.announce_deleted(session, message)


@router.delete("/{chat_id}", status_code=204)
async def delete_chat(
    chat_id: uuid.UUID,
    scope: Literal["me", "everyone"] = Query(default="me"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    member_ids, keys = await chat_service.delete_chat(session, chat_id, current_user.id, scope)
    await session.commit()
    await attachments_service.erase_objects(keys)
    if member_ids is not None:
        async with post_commit_fanout(f"chat.deleted {chat_id}"):
            await hub.send_to_users(
                member_ids,
                {"type": "chat.deleted", "payload": {"chat_id": str(chat_id)}},
            )


@router.patch("/{chat_id}/pin", response_model=ChatPinUpdate)
async def set_pin(
    chat_id: uuid.UUID,
    body: ChatPinUpdate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> ChatPinUpdate:
    pinned = await chat_service.set_chat_pinned(session, chat_id, current_user.id, body.pinned)
    await session.commit()
    return ChatPinUpdate(pinned=pinned)


@router.patch("/{chat_id}/archive", response_model=ChatArchiveUpdate)
async def set_archive(
    chat_id: uuid.UUID,
    body: ChatArchiveUpdate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> ChatArchiveUpdate:
    archived = await chat_service.set_chat_archived(
        session, chat_id, current_user.id, body.archived
    )
    await session.commit()
    return ChatArchiveUpdate(archived=archived)


@router.post("/{chat_id}/messages/{message_id}/translate", status_code=202)
async def request_translation(
    chat_id: uuid.UUID,
    message_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    """Ask for an existing message to be translated into the caller's language."""
    await rate_limit_translation_request(current_user.id)
    await chat_service.request_translation(session, chat_id, current_user.id, message_id)


@router.post("/{chat_id}/translation-preview", response_model=TranslationPreviewRead)
async def translation_preview(
    chat_id: uuid.UUID,
    body: TranslationPreviewRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> TranslationPreviewRead:
    """What the partner in a direct chat will read for this draft.

    A provider failure is answered with an empty preview, not an error: the strip is a
    convenience, and the message itself still sends and translates as it always did.
    """
    await rate_limit_translation_preview(current_user.id)
    provider = preview_provider()
    if provider is None:
        return TranslationPreviewRead()
    try:
        shown = await preview_service.preview(session, provider, current_user, chat_id, body.text)
    except AppError:
        raise
    except Exception:
        logger.exception("translation preview failed")
        return TranslationPreviewRead()
    if shown is None:
        return TranslationPreviewRead()
    return TranslationPreviewRead(target_lang=shown.target_lang, translated_text=shown.translated_text)


@router.patch("/{chat_id}/style", response_model=StylePreferenceUpdate)
async def set_style(
    chat_id: uuid.UUID,
    body: StylePreferenceUpdate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> StylePreferenceUpdate:
    style = await chat_service.set_style_preference(
        session, chat_id, current_user.id, body.style_preference
    )
    await session.commit()
    return StylePreferenceUpdate(style_preference=style)


@router.patch("/{chat_id}/translation", response_model=ChatTranslationUpdate)
async def set_translation(
    chat_id: uuid.UUID,
    body: ChatTranslationUpdate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> ChatTranslationUpdate:
    enabled = await chat_service.set_realtime_translation(
        session, chat_id, current_user.id, body.realtime_translation_enabled
    )
    await session.commit()
    return ChatTranslationUpdate(realtime_translation_enabled=enabled)


@router.post("/{chat_id}/read", status_code=204)
async def mark_read(
    chat_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    read_at = await chat_service.mark_read(session, chat_id, current_user.id)
    await session.commit()

    others = await chat_service.read_receipt_audience(session, chat_id, current_user.id)
    async with post_commit_fanout(f"chat.read {chat_id}"):
        await hub.send_to_users(
            others,
            {
                "type": "chat.read",
                "payload": {
                    "chat_id": str(chat_id),
                    "user_id": str(current_user.id),
                    "read_at": read_at.isoformat(),
                },
            },
        )