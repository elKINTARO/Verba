import hashlib
import json

from app.core.redis import redis_client
from app.services.translation.base import TranslationRequest, TranslationResult
from app.services.translation.prompts import TARGET_RULES

_TTL_SECONDS = 60 * 60 * 24 * 7
"""How long a translation may sit here — and it is a deletion window, not a cache policy.

Deleting a message for everyone empties its text in Postgres and takes its translation
rows with it. It cannot reach this cache: the exact key is a hash of the text *and the
conversation around it at the time*, and that context is not stored anywhere, so the
key cannot be rebuilt from the row being deleted. Nothing can be purged by id, because
no id is here — the value is a bare sentence under a hash.

So the only lever is time, and thirty days was too long a shadow for a message somebody
asked us to forget. A week is the same bound the context-free entries already had, and
costs close to nothing: an exact hit needs the same text under the same conversation,
which has usually moved on within days. Short repeated phrases — where the money
actually is — are carried by the loose key below, which never had a longer life than
this.

The bound to state plainly: a translation of a deleted message can outlive the deletion
by at most seven days, in Redis, unattributed to anyone.
"""
_PREFIX = "tr:cache:v2:"

_LOOSE_MAX_CHARS = 40
_LOOSE_TTL_SECONDS = 60 * 60 * 24 * 7


_STYLE_RULES = "style-rules:5"
_TARGET_RULES = "target-rules:2"
_GENDER_RULES = "gender-rules:4"
_PROMPT_RULES = "prompt-rules:3"


def _normalize(text: str) -> str:
    """Collapse whitespace so cosmetic spacing differences share one entry.
    Case is preserved — it carries meaning and tone the translation depends on.
    """
    return " ".join(text.split())


def _key(req: TranslationRequest) -> str:
    """The tier belongs in the key because it changes the answer.

    It used to be left out, and that was sound while the tier was a pure function
    of the text and the style — the same key could only ever produce the same tier.
    TRANSLATION_FORCE_TIER broke that invariant: with it set, identical text and
    style route somewhere else entirely. Without the tier here, switching the knob
    keeps serving whatever the previous model said, for the full 30-day TTL —
    measured on the cheap tier producing "the deadline is burning" 7 times in 10.

    Including it also makes the switch self-cleaning: old entries are simply never
    looked up again and age out on their own, so nothing has to be deleted.
    """
    parts = _shared_parts(req) + [_normalize(line) for line in req.context]
    return _PREFIX + hashlib.sha256("\x1f".join(parts).encode()).hexdigest()


def _shared_parts(req: TranslationRequest) -> list[str]:
    """Everything that changes the answer except the conversation around it.

    Style and tier stay: both pick a different register or a different model, so
    dropping either would serve one request's answer to a different question.

    So do the genders, for the same reason: "I'm tired" is "fatigué" from a man and
    "fatiguée" from a woman. They are added only when known and each under its own
    label, so a request with neither hashes exactly as it did before they existed —
    the cache already built stays valid — and a woman writing cannot collide with a
    woman being written to.
    """
    parts = [_normalize(req.text), req.source_lang, req.target_lang, req.style, req.tier]
    parts.append(_PROMPT_RULES)
    if req.style != "auto":
        parts.append(_STYLE_RULES)
    if req.target_lang in TARGET_RULES:
        parts.append(_TARGET_RULES)
    if req.sender_gender or req.recipient_gender:
        parts.append(_GENDER_RULES)
    if req.sender_gender:
        parts.append(f"sender:{req.sender_gender}")
    if req.recipient_gender:
        parts.append(f"recipient:{req.recipient_gender}")
    return parts


def _loose_key(req: TranslationRequest) -> str | None:
    """The context-free key, or None when the message is too long to qualify."""
    if len(_normalize(req.text)) > _LOOSE_MAX_CHARS:
        return None
    digest = hashlib.sha256("\x1f".join(_shared_parts(req)).encode()).hexdigest()
    return _PREFIX + "loose:" + digest


async def lookup(req: TranslationRequest) -> TranslationResult | None:
    """Exact first, then context-free. Never the other way round.

    The exact entry was translated with this very conversation in front of the
    model, so where both exist it is the better answer, and it costs the same to
    read. The loose one is the fallback that turns a paid call into a lookup.
    """
    keys = [k for k in (_key(req), _loose_key(req)) if k is not None]
    for raw in await redis_client.mget(keys):
        if raw is not None:
            break
    else:
        return None
    data = json.loads(raw)
    return TranslationResult(
        text=data["text"],
        provider=data["provider"],
        model=data["model"],
        input_tokens=0,
        output_tokens=0,
        cached=True,
    )


async def store(req: TranslationRequest, result: TranslationResult) -> None:
    payload = json.dumps(
        {"text": result.text, "provider": result.provider, "model": result.model}
    )
    await redis_client.set(_key(req), payload, ex=_TTL_SECONDS)
    loose = _loose_key(req)
    if loose is not None:
        await redis_client.set(loose, payload, ex=_LOOSE_TTL_SECONDS)
