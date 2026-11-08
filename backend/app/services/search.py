import uuid

from sqlalchemy import and_, case, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ChatMember, Message, MessageTranslation

from app.services.chat import hidden_for, translation_shown_to

MIN_QUERY = 2
MAX_HITS = 50


def _escape_like(term: str) -> str:
    """% and _ are LIKE wildcards. Someone searching for "50%" means the character."""
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


async def search_messages(
    session: AsyncSession,
    user_id: uuid.UUID,
    query: str,
    reading_language: str,
    limit: int = MAX_HITS,
) -> tuple[list[tuple[Message, str]], bool]:
    """Messages this user can see, matching `query`, newest first.

    The second element says the list was cut short. A cap that stays quiet reads as
    "these are all of them", and for a common word it never is.

    Returns each hit with the text this reader sees — their own words for their own
    messages, the translation into their reading language for everyone else's. That
    is the same COALESCE the chat history renders, so a hit cannot show text the
    user would not recognise when they land on it.

    The match itself is wider than what is shown: it also looks at the untranslated
    original, because account numbers, addresses and names usually survive
    translation unchanged and are exactly what people search for.

    Membership is the authorization — the join to chat_members is what makes it
    impossible to reach a chat you are not in. There is no chat id from the client
    to be trusted or distrusted.

    The infix ILIKE is served by the pg_trgm GIN indexes from migration 0019 —
    without them this reads every message the user can see.
    """
    term = query.strip()
    if len(term) < MIN_QUERY:
        return [], False

    pattern = f"%{_escape_like(term)}%"
    shown = case((translation_shown_to(user_id), MessageTranslation.translated_text), else_=None)
    stmt = (
        select(Message, shown.label("translated_text"))
        .join(
            ChatMember,
            and_(ChatMember.chat_id == Message.chat_id, ChatMember.user_id == user_id),
        )
        .outerjoin(
            MessageTranslation,
            and_(
                MessageTranslation.message_id == Message.id,
                MessageTranslation.target_lang == reading_language,
            ),
        )
        .where(
            Message.deleted_at.is_(None),
            ~hidden_for(user_id),
            or_(ChatMember.hidden_at.is_(None), Message.created_at > ChatMember.hidden_at),
            or_(
                Message.original_text.ilike(pattern, escape="\\"),
                shown.ilike(pattern, escape="\\"),
            ),
        )
        .order_by(Message.created_at.desc(), Message.id.desc())
        .limit(limit + 1)
    )

    rows = (await session.execute(stmt)).all()
    hits = [(m, translated or m.original_text) for m, translated in rows[:limit]]
    return hits, len(rows) > limit
