MODEL_PRICES: dict[str, tuple[float, float]] = {
    "claude-haiku-4-5": (1.00, 5.00),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5": (2.00, 10.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
    "gemini-3.1-flash-lite": (0.25, 1.50),
    # Standard rate, which starts 2027-01-01. Until 2026-12-31 Google charges the
    # introductory 0.75 / 3.75, so costs shown before then are twice the bill: left high
    # on purpose, because a price that doubles unnoticed is the worse mistake.
    "gemini-3.6-flash": (1.50, 7.50),
}
"""Dollars per million tokens, (input, output), text. The Gemini rows were taken from a
pricing summary on 2026-11-22, not from Google's own page — recheck them there."""

TOKENS_PER_PRICE_UNIT = 1_000_000


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float | None:
    """`None` means "no price for this model" — and never 0.0.

    `message_translations.model` holds whatever the config said at the time, so a
    model this table has never heard of can and will appear. Zero is the one answer
    that must not be given: those tokens were real and somebody paid for them. The
    caller puts them on a line of their own instead, and the missing price is then
    visible rather than silently free.
    """
    price = MODEL_PRICES.get(model)
    if price is None:
        return None
    per_input, per_output = price
    return (input_tokens * per_input + output_tokens * per_output) / TOKENS_PER_PRICE_UNIT
