"""Turning the paragraphs of a document into translated paragraphs.

One call per paragraph is what this module exists to avoid. A fifty-page contract is
around a thousand paragraphs, and a thousand calls would cost roughly a hundred times
a few dozen, take an hour, and translate every sentence with no idea what stood before
it. So paragraphs travel in batches, numbered, and come back numbered.

What the batch buys in money it risks in accounting: if a reply comes back with the
lines shifted by one, every clause of a contract lands in its neighbour's place and
the file looks perfect. That is the failure this module is built around. The count is
checked on every reply, the reader in `prompts` cannot produce a shifted list, and a
batch whose count is wrong is simply asked again one paragraph at a time — where
there is no ordering left to get wrong.

Nothing here raises on a paragraph that will not translate. A document with one
untranslated clause is worth having; nothing at all is not.
"""

import logging
import time
from dataclasses import dataclass, field
from typing import Iterator

from app.services.documents import TextUnit
from app.services.translation import metrics
from app.services.translation.base import TranslationProvider, TranslationRequest
from app.services.translation.prompts import number_units, read_numbered

TIER = "strong"
"""Documents always go to the strong model, whatever they say.

Stated rather than routed. `router.choose_tier` answers a different question — is
this chat message hard enough to be worth the better model — and for a document it
happens to answer "yes" every time, because any batch is longer than the router's
cheap-message ceiling. Relying on that would mean the decision lives in a constant
belonging to chat, where changing it for chat would silently change it for contracts.

It is also the right answer on its own terms. A message translated a little
awkwardly is reread; a clause translated a little awkwardly is signed.
"""

BUDGET_SECONDS = 15 * 60
"""How long one document may spend calling the model before the rest is left alone.

Without a stop there is not one. A batch whose reply is malformed is repeated one
paragraph at a time, and four hundred paragraphs against a thirty-second provider
timeout is over three hours for a single batch — a worker held, a queue entry going
stale under a worker that is still alive, and a bill nobody chose.

Fifteen minutes is far above what a real document needs: forty batches is the most a
document at the character ceiling can produce, and a batch answers in seconds. What
it bounds is the pathological case, and it bounds it in time, which is the only
quantity here that also bounds the money.
"""

_BATCH_CHARACTERS = 5_000
"""How much source text goes into one call, counted in characters.

Characters rather than tokens because nothing here has a tokenizer, and adding one to
divide a list is a dependency for arithmetic. The number is the conservative reading
of "about two thousand tokens": Ukrainian and Polish cost roughly two and a half
characters per token, where English costs four.

It is also the longest paragraph we will translate at all. A paragraph that cannot fit
in one call would have to be split, and no split of a sentence is safe to make; worse,
a reply longer than the provider's output ceiling comes back **truncated**, which
passes the count check and writes half a clause into the document as if it were the
whole one. Five thousand characters is around two pages of unbroken prose in a single
paragraph, so this leaves ordinary documents alone.
"""

_BATCH_UNITS = 400
"""How many paragraphs go into one call, however short they are.

The character ceiling alone is not a ceiling, because it counts the text and not the
numbers in front of it. A spreadsheet of short labels — "Ціна", "USD", "Шт" — is the
ordinary case where that matters: five thousand characters of such labels is a
thousand of them, and a thousand numbered lines is around 4,700 tokens to write back
against the provider's 4,096-token limit. The answer comes back **truncated**, the
count no longer matches, and the batch is repeated one paragraph at a time — a
thousand calls on the expensive model, for one sheet.

Measured, on five thousand characters of source: labels of 3 characters need ~6,900
output tokens, of 5 characters ~4,760, of 12 characters ~3,000. Four hundred lines
holds every one of those under three quarters of the limit, and leaves contract
paragraphs — sixteen to a batch — untouched.
"""

_CONTEXT_PARAGRAPHS = 3
"""How much of the previous batch is shown to the next one, for continuity.

Without it every batch boundary is a place where the model starts again knowing
nothing — a defined term introduced in paragraph 40 is translated one way in that
batch and another way in the next. Three paragraphs is a few per cent of a batch.
"""

logger = logging.getLogger(__name__)


@dataclass
class TranslatedUnits:
    """What came back, addressed by unit id, and what it cost.

    A unit with no entry in `texts` is one nobody managed to translate. That is not an
    error to handle: `documents.rebuild` leaves such a paragraph in its own language,
    which is the whole reason a partly-translated document is possible.

    The token counts are the sum over every call, including the ones whose answers
    were thrown away for having the wrong shape. Those were charged too, and a cost
    report that quietly omits them is a cost report that is wrong.
    """

    texts: dict[str, str] = field(default_factory=dict)
    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0


def batches(units: list[TextUnit]) -> Iterator[list[TextUnit]]:
    """The units grouped into calls, in order, never splitting a paragraph.

    Two ceilings, and a batch closes at whichever it reaches first — see
    `_BATCH_CHARACTERS` for the text and `_BATCH_UNITS` for the lines. A unit too long
    to share a batch with anything gets one to itself; a unit too long even for that
    is left out entirely, because the alternative is silent truncation.
    """
    batch: list[TextUnit] = []
    characters = 0
    for unit in units:
        if len(unit.text) > _BATCH_CHARACTERS:
            logger.warning(
                "leaving a paragraph of %d characters untranslated: it does not fit one call",
                len(unit.text),
            )
            continue
        if batch and (
            characters + len(unit.text) > _BATCH_CHARACTERS or len(batch) >= _BATCH_UNITS
        ):
            yield batch
            batch, characters = [], 0
        batch.append(unit)
        characters += len(unit.text)
    if batch:
        yield batch


async def translate_units(
    provider: TranslationProvider,
    units: list[TextUnit],
    source_lang: str,
    target_lang: str,
) -> TranslatedUnits:
    """Every paragraph translated that could be, and the bill for trying.

    Two failures, told apart deliberately. A reply with the wrong number of lines is a
    problem with the **shape** of one answer, so that batch is repeated one paragraph
    at a time — which is more calls, and worth it. A call that raises is a problem with
    the **provider**, and asking it forty more times in a row would turn one outage
    into forty, so that batch is given up on and the next one starts fresh.
    """
    done = TranslatedUnits()
    context: list[str] = []
    deadline = time.monotonic() + BUDGET_SECONDS
    for batch in batches(units):
        if time.monotonic() > deadline:
            logger.warning("a document ran out of its time budget; the rest keeps its own words")
            break
        try:
            lines = await _call(provider, batch, context, source_lang, target_lang, done)
        except Exception:
            logger.warning(
                "a batch of %d paragraphs could not be translated; keeping the originals",
                len(batch),
            )
            lines = None
        else:
            if lines is None:
                lines = await _one_at_a_time(
                    provider, batch, context, source_lang, target_lang, done, deadline
                )

        if lines is not None:
            done.texts.update(
                {unit.id: line for unit, line in zip(batch, lines) if line is not None}
            )
        context = [unit.text for unit in batch][-_CONTEXT_PARAGRAPHS:]
    return done


async def _call(
    provider: TranslationProvider,
    batch: list[TextUnit],
    context: list[str],
    source_lang: str,
    target_lang: str,
    done: TranslatedUnits,
) -> list[str] | None:
    """One call. The lines, or None when the reply had the wrong number of them.

    Raises whatever the provider raised — the caller needs the two apart, because one
    of them is worth retrying paragraph by paragraph and the other is not.
    """
    text = number_units([unit.text for unit in batch])
    started = time.monotonic()
    try:
        result = await provider.translate(
            TranslationRequest(
                text=text,
                source_lang=source_lang,
                target_lang=target_lang,
                context=context,
                tier=TIER,
                kind="document",
            )
        )
    except Exception:
        metrics.record(target_lang, TIER, None, (time.monotonic() - started) * 1000, "document")
        raise
    metrics.record(target_lang, TIER, result, (time.monotonic() - started) * 1000, "document")

    done.model = result.model
    done.input_tokens += result.input_tokens
    done.output_tokens += result.output_tokens

    lines = read_numbered(result.text)
    if len(lines) != len(batch):
        logger.warning(
            "a batch answered with %d of %d paragraphs; repeating it one at a time",
            len(lines),
            len(batch),
        )
        return None
    return lines


async def _one_at_a_time(
    provider: TranslationProvider,
    batch: list[TextUnit],
    context: list[str],
    source_lang: str,
    target_lang: str,
    done: TranslatedUnits,
    deadline: float,
) -> list[str | None]:
    """The same batch again, one paragraph per call, after its shape came back wrong.

    Stops at the first call that raises rather than working through the rest: a
    provider that has just failed is about to fail again, and the paragraphs after it
    keep their own words either way.

    The deadline is checked here and not only between batches, because this is the
    loop that can run away: it is one call per paragraph, and there are up to four
    hundred of them.
    """
    lines: list[str | None] = []
    for unit in batch:
        if time.monotonic() > deadline:
            logger.warning("a batch ran out of the document's time budget partway through")
            break
        try:
            answered = await _call(provider, [unit], context, source_lang, target_lang, done)
        except Exception:
            logger.warning("giving up on the rest of a batch after a failed call")
            break
        lines.append(answered[0] if answered else None)
    return lines + [None] * (len(batch) - len(lines))
