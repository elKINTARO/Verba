"""One door in and one door out, whatever kind of file is behind it.

Everything above this line — the worker, the queue, the endpoint — knows two
functions and a content type. Which parser opens a `.docx` and which one opens a
`.csv`, that a PDF cannot receive its own translation, that an Office file is a zip
of XML: none of it leaves this package. Adding a sixth format is a row in the table
below and nothing else changes.

The ceilings live here too, and deliberately at this level rather than inside each
parser. A parser's job is to say what is in the file; whether we are willing to pay
to translate that much is one decision, taken once, in the one place every format
passes through.
"""

from typing import Callable, NamedTuple

from app.services.documents import docx, pdf, pdf_out, plain, xlsx
from app.services.documents.limits import TRANSLATABLE, parser_for, refuse_if_too_big
from app.services.documents.model import Document, TextUnit, clean

__all__ = [
    "Document",
    "TextUnit",
    "extract",
    "rebuild",
    "output_format",
    "refuse_if_untranslatable",
    "translatable",
    "OutputFormat",
]


class OutputFormat(NamedTuple):
    """What the translated file will be, which is not always what arrived.

    Only a PDF changes shape — see decision R3 — but the caller has to ask every
    time, because a caller that asks only for PDFs is a caller that will forget when
    a sixth format arrives.
    """

    content_type: str
    extension: str


class _Format(NamedTuple):
    extract: Callable[[bytes], Document]
    rebuild: Callable[[bytes, dict[str, str]], bytes]
    output: OutputFormat


_DOCX_OUT = OutputFormat(pdf_out.OUTPUT_CONTENT_TYPE, pdf_out.OUTPUT_EXTENSION)

_FORMATS: dict[str, _Format] = {
    "docx": _Format(docx.extract, docx.rebuild, _DOCX_OUT),
    "xlsx": _Format(
        xlsx.extract,
        xlsx.rebuild,
        OutputFormat(
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ".xlsx"
        ),
    ),
    "pdf": _Format(pdf.extract, pdf_out.rebuild, _DOCX_OUT),
    "text": _Format(plain.extract_text, plain.rebuild_text, OutputFormat("text/plain", ".txt")),
    "csv": _Format(plain.extract_csv, plain.rebuild_csv, OutputFormat("text/csv", ".csv")),
}


def _format(content_type: str) -> _Format:
    return _FORMATS[parser_for(content_type)]


def extract(content_type: str, data: bytes) -> Document:
    """The translatable text of a file, or a refusal.

    The size is checked after parsing rather than before, because the thing being
    limited is not the file — it is the bill. A 300 KB spreadsheet can hold two
    million characters and a 20 MB PDF can hold three scanned pages and no text at
    all; only the parsed document knows which of those it is.
    """
    document = _format(content_type).extract(data)
    refuse_if_too_big(document.unit_count, document.character_count)
    return document


def rebuild(content_type: str, data: bytes, translations: dict[str, str]) -> bytes:
    """The same file with the translations in it, addressed by unit id.

    A unit with no entry keeps its original words, in every format. That is what
    makes a partly-translated document a document rather than a failure.

    The translations are cleaned here for the same reason the ceilings are checked
    here: it is one rule about text arriving from the model, and the door every
    format passes through is the one place to apply it once rather than five times.
    """
    return _format(content_type).rebuild(
        data, {unit_id: clean(text) for unit_id, text in translations.items()}
    )


def output_format(content_type: str) -> OutputFormat:
    return _format(content_type).output


def translatable(content_type: str) -> bool:
    """Whether there is a parser for this kind of file. A question, not a refusal.

    The same knowledge as `refuse_if_untranslatable` asked the other way round, and
    both are needed: an endpoint has to refuse, and a page of twenty holiday photos has
    to be able to skip asking the database about translations of pictures.
    """
    return content_type in TRANSLATABLE


def refuse_if_untranslatable(content_type: str) -> None:
    """Whether this kind of file can be translated at all, decided without opening it.

    Asked before anything is written down or queued, so a photo is refused by the
    button rather than by a worker twenty minutes later. Behind this door like
    everything else: the caller names a content type and never learns which parser
    would have answered to it.
    """
    _format(content_type)
