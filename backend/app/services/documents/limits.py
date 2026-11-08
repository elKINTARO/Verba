"""What we can read, and how much of it we are willing to pay to translate.

Every number here is a ceiling on somebody else's tap. Translating a document is
the one action in the app where a single press costs real money, so the limits are
named and justified rather than felt out at the call site.

Nothing here opens a file. The type is settled first, on a string — refusing a
`.png` should not require unzipping it, and a refusal that arrives before the bytes
are touched is the only kind that cannot be made expensive by the file itself.
"""

from typing import Iterable

from app.core.errors import (
    DocumentTooLargeError,
    UnsupportedFileError,
)
from app.services.documents.model import TextUnit
from app.services.media import DOCX, XLSX

TRANSLATABLE: dict[str, str] = {
    DOCX: "docx",
    XLSX: "xlsx",
    "application/pdf": "pdf",
    "text/plain": "text",
    "text/csv": "csv",
}

MAX_CHARACTERS = 200_000

MAX_UNITS = 3_000

MAX_ZIP_ENTRIES = 1_000

MAX_UNCOMPRESSED_BYTES = 80 * 1024 * 1024

MAX_XML_PART_BYTES = 32 * 1024 * 1024
"""The largest single XML part we will hold whole in order to parse it.

The archive's own ceiling is 80 MB for everything together, and reading a part of
that size took twice that — 160 MB — before a single element was counted, because
the stream is assembled in memory on the way out. The parts that are parsed are
the text of a document, and the text of a document at the 200 000-character ceiling
is around 10 MB of XML even in Word's most verbose markup; a third of the archive
budget is room to spare for that and a limit on what an attacker can make us hold.
Parts we only copy or search through are streamed, and never held whole.
"""

MAX_PIECES = 200_000
"""How many separate things a file may make us hold before we have counted the bill.

The two ceilings above are about money and are checked on the finished text. This
one is about memory, and has to be checked **before** the text exists, because
building it is where the memory goes. Measured when the first two stood alone: a
110 KB `.docx` of two million empty paragraphs took 3.1 GB and four minutes to
parse, and 4 MB of semicolons in a `.csv` took 805 MB — all of it spent on pieces
holding no letter at all, which `MAX_UNITS` does not count and so never stopped.
The worker has 512 MB and shares it with every message being translated.

One number for every kind of piece — a line, a cell, an XML element, a PDF object,
a unit of any sort — because each costs roughly the same few hundred bytes once
parsed (an ElementTree element on real Word markup: ~350). Two hundred thousand is
~70 MB at worst. Real documents sit far below it: a Google Docs export measured
1.05 elements per character, so a file at the 200 000-character ceiling is about
210 000 elements — and one that size is refused for its length anyway.
"""

MAX_PDF_PAGE_CONTENT_BYTES = 256 * 1024
MAX_PDF_CONTENT_BYTES = 4 * 1024 * 1024
"""How much drawing a PDF's pages may ask us to lay out, per page and altogether.

Reading text out of a page means replaying its drawing instructions, and that cost
was measured as linear and steep: ~120 MB and 12 s for every megabyte of them. A
59 KB file whose one page decompressed to 40 MB of instructions was still going
after three minutes, at 1.1 GB. An ordinary page of text is ~2.3 KB, so a quarter
of a megabyte is a hundred times that; four megabytes for the whole file is far
more than the 200 000-character ceiling could ever fill with words.
"""

MAX_PDF_OBJECTS = 50_000
"""A PDF's objects, counted on the raw bytes before the file is opened.

A PDF cannot be split into pieces without parsing it, and parsing is the cost: pypdf
spent 105 MB building the page list of a 4 MB file holding 50 000 empty pages. So
the objects are counted from what the file declares — each object's header, each
cross-reference row, each `/Size` and `/N` — which over-counts an honest file by
two or three times and still leaves a 300-page report near a tenth of this.
"""


def parser_for(content_type: str) -> str:
    """Which parser reads this type, or a refusal.

    `UnsupportedFileError` rather than a document-specific error: 415 already means
    "not that kind of file", and it is the same answer the upload would have given.
    The client never shows this one — the button only appears on a type that is in
    the table — which is exactly why it is here. It is the boundary check for the
    case where the client is wrong, old, or not ours.
    """
    parser = TRANSLATABLE.get(content_type)
    if parser is None:
        raise UnsupportedFileError("that kind of file cannot be translated")
    return parser


def refuse_if_too_many(pieces: int) -> None:
    if pieces > MAX_PIECES:
        raise DocumentTooLargeError("that document has too many parts to read")


def counted(units: Iterable[TextUnit]) -> list[TextUnit]:
    """Every unit a parser yields, refusing the moment there are too many to hold.

    Checked one unit at a time rather than on the finished list, which would be
    checking after the memory was spent. Units of every kind count, including the
    empty ones: they are exactly what the memory went on.
    """
    kept: list[TextUnit] = []
    for unit in units:
        kept.append(unit)
        refuse_if_too_many(len(kept))
    return kept


def refuse_if_too_big(units: int, characters: int) -> None:
    """Both ceilings, checked together, before a single token is spent.

    Called once the text is out of the file and before anything reaches the model:
    a document that is too big is refused after parsing (which is cheap, local and
    already paid for) rather than after half of it has been translated (which is
    neither).
    """
    if units > MAX_UNITS or characters > MAX_CHARACTERS:
        raise DocumentTooLargeError("that document is too long to translate")
