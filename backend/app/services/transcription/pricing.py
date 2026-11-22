STT_PRICES_PER_MINUTE: dict[str, float] = {
    "gpt-transcribe": 0.0045,
    "gemini-3.5-transcribe": 0.0065,
    "mock-1": 0.0,
}
"""Dollars per minute of audio, from the provider's own price page (checked 2026-10-16).

`gemini-3.5-transcribe` is the exception to "per minute": Google bills it by tokens,
$2.00 per million in and $12.00 per million out (rates taken from a pricing summary on
2026-11-22, not from Google's own page — recheck them there). The figure here is those
rates turned into a minute: measured on real calls, a minute of speech cost about 1660
tokens in (25 a second of audio, plus the instruction) and 250 out, which comes to
$0.0063; rounded up, because this table feeds the daily ceiling and an estimate that is
a little high is the safe side of it.

An entry has to be added by hand when a model is chosen, and the app will not start
with one chosen that is not here — see `Settings`. The stand-in is listed at an honest
zero rather than left out, so that "free" is something this table says and not
something its absence implies.
"""

MS_PER_MINUTE = 60_000


def cost_usd(model: str, audio_ms: int) -> float | None:
    """`None` means "no price for this model" — and never 0.0.

    The same rule as `translation.pricing.cost_usd`: the audio was real and somebody
    paid for it, so a model this table has never heard of is reported as unpriced and
    not as free.
    """
    price = STT_PRICES_PER_MINUTE.get(model)
    if price is None:
        return None
    return audio_ms * price / MS_PER_MINUTE
