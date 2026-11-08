"""Reading the text out of a PDF — and only that.

A PDF has no paragraphs. It has glyphs at coordinates, and the fact that a run of
them reads as a sentence is something the reader's eye does, not something the file
says. Paragraphs are therefore reconstructed here by a rule, and a rule can be
wrong: the blank line is the only signal a PDF reliably gives about where one
thought ends and the next begins.

There is no `rebuild` in this module, and that is the point of decision R3. Putting
a longer translation back between the same coordinates means re-typesetting the
document — different line breaks, different page breaks, a table that no longer
fits its box. The honest deliverable is the text of the document in a format that
has paragraphs, which is what the next step builds; a PDF that looks like the
original and quietly lies about the layout is worse than one that admits it.
"""

import re
from io import BytesIO

import pypdf.filters
from pypdf import PdfReader
from pypdf.errors import LimitReachedError, PyPdfError

from app.core.errors import DocumentTooLargeError, DocumentUnreadableError
from app.services.documents import limits
from app.services.documents.model import Document, TextUnit


_EXTRACTION_MODE = "layout"

pypdf.filters.ZLIB_MAX_OUTPUT_LENGTH = limits.MAX_PDF_CONTENT_BYTES


_ADDRESS = "page:{page}:block:{index}"

_OBJECT_HEADER = re.compile(rb"(?<!\d)\d++\s++\d++\s++obj\b")
_XREF_ROW = re.compile(rb"\d{10} \d{5} [fn]")
_DECLARED_COUNT = re.compile(rb"/(?:Size|N)\s+(\d{1,9})")
_EMBEDDED_FILE_PARAMS = re.compile(rb"/Params\s*<<\s*$")


def _refuse_if_too_many_objects(data: bytes) -> None:
    """Refuse a PDF that holds more objects than we will build, before building any.

    Every way a PDF can tell a reader how many objects to expect is counted: the
    objects written out, the rows of a cross-reference table, and the `/Size` and
    `/N` of cross-reference and object streams, whose contents are compressed and
    cannot be counted from here. Added together, which only ever over-counts.

    ponytail: bounded by what the file declares. A stream that declares fewer objects
    than it holds is read only as far as it declares, which is what makes this hold;
    a parser bug that ignores the declaration would get past it. Parsing in a child
    process with a memory limit is the upgrade, if one ever shows up in Sentry.
    """
    objects = sum(1 for _ in _OBJECT_HEADER.finditer(data))
    objects += sum(1 for _ in _XREF_ROW.finditer(data))
    objects += sum(
        int(declared.group(1))
        for declared in _DECLARED_COUNT.finditer(data)
        if not _EMBEDDED_FILE_PARAMS.search(data, max(0, declared.start() - 64), declared.start())
    )
    if objects > limits.MAX_PDF_OBJECTS:
        raise DocumentTooLargeError("that PDF has too many parts to read")


def address(page: int, index: int) -> str:
    return _ADDRESS.format(page=page, index=index)


def page_of(unit_id: str) -> int:
    """Which page of the original this paragraph came from.

    The address format is this module's, so reading it back is too. The builder that
    turns a translated PDF into a Word file needs the page boundaries to put the page
    breaks in, and having it split the string itself would make the format two
    modules' business and neither one's responsibility.
    """
    return int(unit_id.split(":")[1])


def _blocks(page_text: str) -> list[str]:
    """The paragraphs of one page: runs of lines with a blank line between them.

    The lines inside a block are joined with a space, for the same reason a Word
    paragraph's runs are stitched together — a PDF breaks a sentence at the right
    margin, and half a sentence is not a translatable thing.

    ponytail: a word hyphenated across a line break stays hyphenated, so
    "догово-" + "ру" reaches the model as "догово- ру". Removing the hyphen would
    fix that and break every compound that legitimately ends a line with one —
    "бізнес-" + "план" becoming "бізнесплан" is the worse error, and in Ukrainian
    and German it is the commoner one.
    """
    blocks: list[str] = []
    current: list[str] = []
    for line in page_text.splitlines():
        if line.strip():
            current.append(line.strip())
            continue
        if current:
            blocks.append(" ".join(current))
            current = []
    if current:
        blocks.append(" ".join(current))
    return blocks


def _page_texts(reader: PdfReader):
    """(page number, its text), refusing before laying out more drawing than we allow."""
    drawn = 0
    for number, page in enumerate(reader.pages):
        contents = page.get_contents()
        size = len(contents.get_data()) if contents is not None else 0
        drawn += size
        if size > limits.MAX_PDF_PAGE_CONTENT_BYTES or drawn > limits.MAX_PDF_CONTENT_BYTES:
            raise DocumentTooLargeError("that PDF has too much on its pages to read")
        yield number, page.extract_text(extraction_mode=_EXTRACTION_MODE) or ""


def extract(data: bytes) -> Document:
    """Every paragraph of every page, addressed by where it was found.

    A file with no text at all is refused rather than returned empty. That is not a
    technicality: it is the commonest PDF in an office — a contract someone
    photographed or ran through a scanner — and the only useful thing to say about
    it is that it is a picture of a page rather than a page. An empty document would
    instead reach the reader as a translation that came back blank.
    """
    _refuse_if_too_many_objects(data)
    try:
        reader = PdfReader(BytesIO(data))
        units = limits.counted(
            TextUnit(id=address(number, index), text=block)
            for number, text in _page_texts(reader)
            for index, block in enumerate(_blocks(text))
        )
    except LimitReachedError as unpacked:
        raise DocumentTooLargeError("that PDF unpacks to too much") from unpacked
    except (PyPdfError, ValueError, KeyError, OSError) as broken:
        raise DocumentUnreadableError("that PDF could not be read") from broken

    document = Document(kind="pdf", units=units)
    if not document.unit_count:
        raise DocumentUnreadableError("that PDF is a picture of a page, not text")
    return document
