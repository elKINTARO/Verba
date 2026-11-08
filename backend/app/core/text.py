import unicodedata

_INVISIBLE_CATEGORIES = frozenset({"Cc", "Cf", "Zs", "Zl", "Zp"})


def has_visible_content(text: str) -> bool:
    """True when the text renders as something a person can actually see.

    `str.strip()` alone is not enough: it removes spaces and newlines but leaves
    zero-width characters, which is how blank messages slipped past a
    `min_length=1` check and became empty bubbles and paid translation calls.
    """
    return any(unicodedata.category(ch) not in _INVISIBLE_CATEGORIES for ch in text)

