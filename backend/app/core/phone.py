import re

from app.core.errors import BadRequestError

_E164 = re.compile(r"^\+[1-9][0-9]{7,14}$")


def normalize_phone(raw: str) -> str:
    """One number, one string. Spacing and punctuation are how people write, not
    how a number is identified — and two spellings of the same number would be two
    rows in `allowed_phones` and two accounts in `users`.

    Lives in `core` rather than beside sign-in because the allow-list needs it too,
    and sign-in needs the allow-list: putting it in either one would close a circle.

    `[0-9]`, never `\\d`: in Python `\\d` is any Unicode decimal digit, so `+1234567٨`
    — an Arabic-Indic eight — passed as a valid number. That broke nothing about
    access, since the list compares exact strings, but it let an administrator list a
    number that looks right on screen and can never receive a code, and nobody would
    find out why. Refused outright rather than converted: a number pasted from
    somewhere that writes digits that way deserves a look before it goes on the list.
    """
    cleaned = re.sub(r"[\s\-().]", "", raw or "")
    if not _E164.match(cleaned):
        raise BadRequestError("invalid phone number")
    return cleaned
