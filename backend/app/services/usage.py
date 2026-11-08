import datetime as dt
import logging
from dataclasses import dataclass

from sqlalchemy import func, literal, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models import DocumentTranslation, MessageTranslation, VoiceTranscript
from app.schemas.admin import UsageDay, UsageModelRow, UsageSummary
from app.services.transcription import pricing as speech_pricing
from app.services.translation.pricing import MODEL_PRICES, TOKENS_PER_PRICE_UNIT, cost_usd

logger = logging.getLogger(__name__)

MAX_DAYS = 90


@dataclass
class _Bucket:
    translations: int = 0
    cached: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost: float = 0.0
    priced: bool = True


def _today() -> dt.date:
    return dt.datetime.now(dt.timezone.utc).date()


NEVER_CACHED = literal(False).label("cached")
"""What a table with no cache column contributes to the `cached` slot.

Document translations have no cache: the same file into the same language is not
translated twice because the row already exists, which is a lock, not a cache, and
it costs nothing to check.
"""


def _by_day(entity, cached, since: dt.datetime, *extra):
    """One row per (day, model, cached) for whichever table is paying.

    Two tables spend money on translation and neither knows about the other: a
    message is charged once and may be a cache hit, a document is charged over many
    calls and never is. Read separately and added up in Python, because a SQL UNION
    would need the two shapes forced into one to save a round trip on a screen two
    people open.

    `cached` is passed in rather than looked for on the entity. Asking a table
    whether it happens to have that attribute means a column renamed on one side
    silently turns every message into an uncached one, and the screen would go on
    showing a number — a smaller one — with nothing to say it had changed meaning.
    """
    in_utc = entity.created_at.op("AT TIME ZONE")(text("'UTC'"))
    day_column = func.date_trunc("day", in_utc).label("day")
    return (
        select(
            day_column,
            entity.model,
            cached,
            func.count().label("translations"),
            func.coalesce(func.sum(entity.input_tokens), 0).label("input_tokens"),
            func.coalesce(func.sum(entity.output_tokens), 0).label("output_tokens"),
        )
        .where(entity.created_at >= since, *extra)
        .group_by(day_column, entity.model, cached)
    )


async def _voice_by_day(session: AsyncSession, since: dt.datetime):
    """One row per (day, model) of recognised speech: how many recordings and how long.

    Dated by when the audio was recognised, as the ceiling dates it, and only rows that
    cost something — those with a recorded length."""
    finished = func.coalesce(VoiceTranscript.finished_at, VoiceTranscript.created_at)
    day_column = func.date_trunc("day", finished.op("AT TIME ZONE")(text("'UTC'"))).label("day")
    return (
        await session.execute(
            select(
                day_column,
                VoiceTranscript.model,
                func.count().label("recordings"),
                func.sum(VoiceTranscript.audio_ms).label("audio_ms"),
            )
            .where(finished >= since, VoiceTranscript.audio_ms.is_not(None))
            .group_by(day_column, VoiceTranscript.model)
        )
    ).all()


async def summary(session: AsyncSession, days: int) -> UsageSummary:
    """What translation cost over the last `days` calendar days.

    Whole days, in UTC, ending with today — so a window of 30 is 30 bars, not 29 and
    a stub. The company is at UTC+3, so a day here turns over at 03:00 local; for a
    cost figure that is close enough, and the alternative is a timezone setting on a
    screen two people open.

    One aggregate for the whole window. Grouping by day, model and `cached` gives at
    most a few hundred rows for a hundred people; folding them in Python is where the
    money is worked out, because the prices live in code and SQL has no business
    knowing them.

    What this cannot see, and why the screen says "estimate" rather than a figure:
    the numbers are derived from rows that are still there. Editing a message deletes
    its translations before the new ones land (`chat.edit_message`, and for a good
    reason of its own), and deleting an account takes its messages and their
    translations with it. Money that was really spent leaves the ledger afterwards, so
    this reads low — as does the older gap, that a failed call burns tokens and writes
    no row at all. Making it exact means an append-only table of usage events, which
    is a different feature from this one.
    """
    first_day = _today() - dt.timedelta(days=days - 1)
    since = dt.datetime.combine(first_day, dt.time.min, tzinfo=dt.timezone.utc)

    messages = (
        await session.execute(_by_day(MessageTranslation, MessageTranslation.cached, since))
    ).all()
    documents = (
        await session.execute(
            _by_day(
                DocumentTranslation,
                NEVER_CACHED,
                since,
                DocumentTranslation.model.is_not(None),
            )
        )
    ).all()
    rows = [*messages, *documents]

    per_model: dict[str, _Bucket] = {}
    per_day: dict[dt.date, _Bucket] = {}
    for row in rows:
        cost = cost_usd(row.model, row.input_tokens, row.output_tokens)

        model = per_model.setdefault(row.model, _Bucket())
        model.translations += row.translations
        model.cached += row.translations if row.cached else 0
        model.input_tokens += row.input_tokens
        model.output_tokens += row.output_tokens
        if cost is None:
            model.priced = False
        else:
            model.cost += cost

        day = per_day.setdefault(row.day.date(), _Bucket())
        day.translations += row.translations
        day.cost += cost or 0.0

    voice_cost = 0.0
    voice_recordings = voice_ms = unpriced_voice = 0
    for row in await _voice_by_day(session, since):
        cost = speech_pricing.cost_usd(row.model, row.audio_ms) if row.model else None
        voice_recordings += row.recordings
        voice_ms += row.audio_ms
        if cost is None:
            unpriced_voice += row.recordings
            continue
        voice_cost += cost
        per_day.setdefault(row.day.date(), _Bucket()).cost += cost

    return UsageSummary(
        days=days,
        since=first_day,
        translations=sum(b.translations for b in per_model.values()),
        documents=sum(row.translations for row in documents),
        cached=sum(b.cached for b in per_model.values()),
        input_tokens=sum(b.input_tokens for b in per_model.values()),
        output_tokens=sum(b.output_tokens for b in per_model.values()),
        voice_recordings=voice_recordings,
        voice_seconds=voice_ms // 1000,
        voice_cost_usd=round(voice_cost, 4),
        unpriced_voice=unpriced_voice,
        cost_usd=round(sum(b.cost for b in per_model.values() if b.priced) + voice_cost, 4),
        saved_usd=round(sum(_saved(b) for b in per_model.values()), 4),
        unpriced_translations=sum(
            b.translations - b.cached for b in per_model.values() if not b.priced
        ),
        models=[
            UsageModelRow(
                model=name,
                translations=b.translations,
                cached=b.cached,
                input_tokens=b.input_tokens,
                output_tokens=b.output_tokens,
                cost_usd=round(b.cost, 4) if b.priced else None,
            )
            for name, b in sorted(per_model.items(), key=lambda item: -item[1].cost)
        ],
        daily=[
            UsageDay(
                day=day,
                translations=per_day[day].translations if day in per_day else 0,
                cost_usd=round(per_day[day].cost, 4) if day in per_day else 0.0,
            )
            for day in (first_day + dt.timedelta(days=n) for n in range(days))
        ],
    )


def _saved(bucket: _Bucket) -> float:
    """What the cache spared us, and why it cannot be read off the rows themselves.

    A cached translation is stored with `input_tokens = 0, output_tokens = 0` — the
    cache keeps the text, not the bill of the call that produced it. So the honest
    answer is not "what these rows cost" (that is zero by construction, and a
    permanent zero on a screen is worse than no number) but "what a translation of
    this kind costs when it is actually bought", times the number of times it was
    not. A model with nothing paid in the window has no basis, and contributes
    nothing rather than a guess.
    """
    paid = bucket.translations - bucket.cached
    if not bucket.priced or paid <= 0 or bucket.cached <= 0:
        return 0.0
    return bucket.cost / paid * bucket.cached


def _at_least(model: str, input_tokens: int, output_tokens: int) -> float:
    """What these tokens cost, or what the dearest model we know of would charge.

    `cost_usd` answers `None` for a model nobody has priced, and on the usage screen
    that is right: it puts those translations on a line of their own rather than
    pretending they were free. A guard cannot do that. Unpriced has to mean expensive
    here, or changing one config value to an unlisted model would switch the ceiling
    off without anybody noticing.
    """
    known = cost_usd(model, input_tokens, output_tokens)
    if known is not None:
        return known
    dearest_in, dearest_out = max(MODEL_PRICES.values(), key=lambda price: price[1])
    return (input_tokens * dearest_in + output_tokens * dearest_out) / TOKENS_PER_PRICE_UNIT


async def spent_today(session: AsyncSession) -> float:
    """What document translation has cost the company since midnight UTC.

    The same rows, the same prices and the same day boundary the usage screen uses, so
    the number that stops the button is the number an administrator can go and look at.
    Documents only — messages are not refusable and are not counted against this.
    """
    since = dt.datetime.combine(
        dt.datetime.now(dt.timezone.utc).date(), dt.time.min, tzinfo=dt.timezone.utc
    )
    rows = await session.execute(
        select(
            DocumentTranslation.model,
            func.coalesce(func.sum(DocumentTranslation.input_tokens), 0),
            func.coalesce(func.sum(DocumentTranslation.output_tokens), 0),
        )
        .where(DocumentTranslation.created_at >= since, DocumentTranslation.model.is_not(None))
        .group_by(DocumentTranslation.model)
    )
    return sum(_at_least(model, inputs, outputs) for model, inputs, outputs in rows)


async def the_day_is_spent(session: AsyncSession) -> bool:
    """Has document translation used up what the company allows itself today.

    **Asked twice, and the second time is the one that binds.** A row costs nothing
    until it finishes, so this reads what has been *recorded*, and work in flight
    weighs zero. Ask it only when the button is pressed and a burst of presses all see
    the same empty ledger: forty orders against a ten-dollar ceiling measured $98.40,
    with nothing refused. So `documents.worker` asks again immediately before it spends
    anything, where the documents before it have already written down what they cost —
    and the overshoot really is the one document in flight.

    A ceiling of zero or less means no ceiling, which is how the check is turned off.
    """
    ceiling = settings.document_daily_budget_usd
    if ceiling <= 0:
        return False
    spent = await spent_today(session)
    if spent < ceiling:
        return False
    logger.error(
        "the daily document translation budget is spent: %.2f of %.2f USD", spent, ceiling
    )
    return True


async def voice_spent_today(session: AsyncSession) -> float:
    """What recognising speech has cost the company since midnight UTC.

    The same day boundary as `spent_today`, read from when the audio was recognised
    (`finished_at`) and from when the row was made only if it has not finished: a
    recording ordered on Monday, failed, and recognised on Wednesday is Wednesday's
    money, and Wednesday's ceiling must see it. A row with no audio length yet — pending,
    or failed before the provider answered — weighs nothing, so work in flight is not
    counted until it is recorded; the worker asks again before it spends. A model the
    price table does not know is charged at the dearest one it does, for the reason
    `_at_least` gives: those minutes were real and "free" is the one wrong answer.
    """
    since = dt.datetime.combine(
        dt.datetime.now(dt.timezone.utc).date(), dt.time.min, tzinfo=dt.timezone.utc
    )
    rows = await session.execute(
        select(VoiceTranscript.model, func.coalesce(func.sum(VoiceTranscript.audio_ms), 0))
        .where(
            func.coalesce(VoiceTranscript.finished_at, VoiceTranscript.created_at) >= since,
            VoiceTranscript.audio_ms.is_not(None),
        )
        .group_by(VoiceTranscript.model)
    )
    dearest = max(speech_pricing.STT_PRICES_PER_MINUTE.values())
    total = 0.0
    for model, milliseconds in rows:
        known = speech_pricing.cost_usd(model, int(milliseconds)) if model else None
        total += known if known is not None else int(milliseconds) * dearest / speech_pricing.MS_PER_MINUTE
    return total


async def voice_day_is_spent(session: AsyncSession) -> bool:
    """Has speech recognition used up what the company allows itself today.

    A ceiling of zero means none is allowed, the opposite of documents, where zero
    switches the check off: here a number is the only way to say "not today" without
    touching the provider, and `Settings` refuses a negative one.
    """
    ceiling = settings.voice_daily_budget_usd
    spent = await voice_spent_today(session)
    if spent < ceiling:
        return False
    logger.error("the daily speech recognition budget is spent: %.2f of %.2f USD", spent, ceiling)
    return True
