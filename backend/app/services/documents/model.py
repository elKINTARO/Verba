"""What a document looks like once the format is off it.

Four parsers read four file formats and all of them hand back the same two shapes,
so everything downstream — batching, the prompt, the count that decides whether we
can afford this — is written once and knows nothing about zip archives or PDFs.

The pair is deliberately dumb. It holds text and the addresses that text came from,
and it does not know how to read a file or how to write one back.
"""

from dataclasses import dataclass

_ALLOWED_CONTROLS = frozenset({0x09, 0x0A, 0x0D})


def _writable(code: int) -> bool:
    """The XML 1.0 `Char` production, which also happens to exclude half-characters."""
    if code in _ALLOWED_CONTROLS:
        return True
    return 0x20 <= code <= 0xD7FF or 0xE000 <= code <= 0xFFFD or 0x10000 <= code <= 0x10FFFF


def clean(text: str) -> str:
    """Text with the characters no document can hold taken out of it.

    Applied to everything on its way **into** a file — the translations the model
    returned, and the source text a parser recovered. Both are decoded bytes that
    nobody has vouched for, and two kinds of character in them are file-destroying.

    A lone surrogate (U+D800–U+DFFF) is half of a character. Python holds one
    happily and refuses to encode it, so it passes every check we make and then
    raises `UnicodeEncodeError` at the moment the archive is written — after the
    translation has been paid for, and reaching the user as a 500 rather than as a
    file.

    Control characters are the quieter one. XML 1.0 admits none of them except tab,
    newline and carriage return, so a stray `\\x00` in a translated paragraph
    produces a `.docx` that is written without complaint and refused by Word.

    One rule for all five formats, including the two that are not XML. A control
    character is not part of the sentence in a `.txt` either, and having a single
    rule is worth more than a second one that is marginally more permissive.
    """
    return "".join(character for character in text if _writable(ord(character)))


@dataclass(frozen=True)
class TextUnit:
    """One paragraph, one cell, one line — and where in the file it was found.

    `id` is an address, not a label: `word/document.xml:p:17`, `xl/sharedStrings:412`.
    It is the whole reason a translation can be put back **where it came from**
    rather than appended to the end of the file, and it is why parsers must generate
    it from position rather than from content — two identical paragraphs are two
    different places.

    Frozen because a unit is what the file said. The translation is a separate map
    keyed by `id`, which is also what makes a partly-failed document possible: the
    units nobody managed to translate simply have no entry, and rebuilding leaves
    their original text in place.
    """

    id: str
    text: str

    @property
    def translatable(self) -> bool:
        """False for anything with no letter anywhere in it.

        One test rather than two, and it covers both cases the parsers produce.
        Empty and whitespace-only units are the common one — a `.docx` is full of
        empty paragraphs used as spacing. Numbers are the expensive one: a
        spreadsheet is mostly `1 250,00`, `2026-09-02` and `-4,7%`, and sending
        those to a model means paying per cell to be handed back what we sent.

        Note this also settles the invisible-character case that
        `core.text.has_visible_content` exists for, so it is not called here: a
        zero-width space is not a letter either.

        Numbers are left exactly as written, including the decimal comma. A German
        reader writes `1.250,00` where an English one writes `1,250.00`, and
        converting between them is localisation, not translation. It is also the
        single most dangerous edit a model could make to a contract — a misplaced
        separator is a factor of a thousand — so nothing here invites it to try.
        """
        return any(character.isalpha() for character in self.text)


@dataclass(frozen=True)
class Document:
    """Every unit a file yielded, in the order it yielded them.

    Untranslatable units are kept rather than filtered out at parse time. If each
    parser dropped them itself, the rule for what is worth translating would be
    written four times and would drift — and the counts below would then measure
    whatever each parser happened to keep.
    """

    kind: str
    units: list[TextUnit]

    def __post_init__(self) -> None:
        """Two units may not share an address.

        A duplicate is not a small problem: translations are looked up by id, so two
        paragraphs claiming the same one means the second silently receives the
        first one's text. In a contract that is not a glitch, it is a different
        sentence. Parsers build ids from position, so a collision is a bug in a
        parser and belongs here, loudly, rather than in the output nobody reads
        twice.
        """
        seen = {unit.id for unit in self.units}
        if len(seen) != len(self.units):
            raise ValueError("two text units share an id")

    @property
    def to_translate(self) -> list[TextUnit]:
        return [unit for unit in self.units if unit.translatable]

    @property
    def unit_count(self) -> int:
        """How many units will actually reach the model.

        The ceilings are about what a press costs, and an empty paragraph costs
        nothing — counting it would refuse a perfectly ordinary document for being
        double-spaced.
        """
        return len(self.to_translate)

    @property
    def character_count(self) -> int:
        return sum(len(unit.text) for unit in self.to_translate)
