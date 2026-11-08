"""Plain text and CSV — the two formats with no format.

They share an encoding problem and nothing else, which is why they are in one module
and behind two parsers. A `.txt` is a list of lines. A `.csv` is a grid, and treating
it as a list of lines is how a spreadsheet comes back with its columns merged: the
model would be handed `Найменування;Ціна;12` and asked to return the same shape, and
a promise the model has to keep is not a promise. Split into fields, only the words
are ever sent, and the delimiters are ours to write back.

Skipping the numbers is also most of the file: a thousand-row export is a thousand
rows of figures and a handful of headings.
"""

import codecs
import csv
from dataclasses import dataclass
from io import StringIO

from app.core.errors import DocumentUnreadableError
from app.services.documents.limits import counted, refuse_if_too_many
from app.services.documents.model import Document, TextUnit

_DELIMITERS = ",;\t|"
_LINE_BREAKS = "\n\r\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029"
_SNIFF_SAMPLE = 8192


@dataclass(frozen=True)
class _Decoded:
    body: str
    bom: bool


def _decode(data: bytes) -> _Decoded:
    """The text, and whether the file it came from was a Windows file.

    UTF-8 first, then cp1251, for the reason `media._is_text` already carries: the
    most ordinary file in a Ukrainian office is a CSV exported from Excel on Windows,
    and it is cp1251.

    The flag is not "there was a BOM", it is "this reader needs one". A file that
    arrived as cp1251 came from Windows, and it will be opened again on Windows —
    where Excel reading a UTF-8 CSV without a byte-order mark shows Cyrillic as
    mojibake. The translation is written as UTF-8 whatever came in, because cp1251
    cannot hold most of the languages this app translates into; the mark is what
    stops that being an improvement nobody can read.
    """
    if data.startswith(codecs.BOM_UTF8):
        return _Decoded(data.decode("utf-8-sig"), bom=True)
    try:
        return _Decoded(data.decode("utf-8"), bom=False)
    except UnicodeDecodeError:
        pass
    try:
        return _Decoded(data.decode("cp1251"), bom=True)
    except UnicodeDecodeError as broken:
        raise DocumentUnreadableError("that file is not text we can read") from broken


def _encode(body: str, bom: bool) -> bytes:
    return (codecs.BOM_UTF8 if bom else b"") + body.encode("utf-8")


def _breaks(body: str, *also: str) -> int:
    """How many pieces splitting this text will make, counted without splitting it.

    Every character `str.splitlines` breaks on, and a Windows line ending once rather
    than twice.
    """
    return sum(body.count(mark) for mark in (*_LINE_BREAKS, *also)) - body.count("\r\n") + 1


def _lines(body: str) -> list[str]:
    refuse_if_too_many(_breaks(body))
    return body.splitlines(keepends=True)


def _without_ending(line: str) -> tuple[str, str]:
    """The line's own text, and the newline that followed it.

    Kept apart and put back exactly, so a file written on Windows stays written on
    Windows. Rewriting every `\\r\\n` as `\\n` is invisible in most editors and turns
    the whole file into one line in Notepad.
    """
    parts = line.splitlines()
    content = parts[0] if parts else ""
    return content, line[len(content) :]


def extract_text(data: bytes) -> Document:
    body = _decode(data).body
    units = counted(
        TextUnit(id=f"line:{index}", text=_without_ending(line)[0])
        for index, line in enumerate(_lines(body))
    )
    return Document(kind="text", units=units)


def rebuild_text(data: bytes, translations: dict[str, str]) -> bytes:
    decoded = _decode(data)
    rebuilt = []
    for index, line in enumerate(_lines(decoded.body)):
        content, ending = _without_ending(line)
        rebuilt.append(translations.get(f"line:{index}", content) + ending)
    return _encode("".join(rebuilt), decoded.bom)


def _dialect(body: str) -> csv.Dialect | type[csv.Dialect]:
    """Which character separates the columns, guessed from the file itself.

    A comma in an English export, a semicolon in a Ukrainian or German one — Excel
    picks by the machine's locale, and the file does not say which. Falling back to
    the comma rather than refusing: a one-column file has no delimiter to find, and
    it is still a file worth translating.
    """
    try:
        return csv.Sniffer().sniff(body[:_SNIFF_SAMPLE], delimiters=_DELIMITERS)
    except csv.Error:
        return csv.excel


def _rows(body: str) -> list[list[str]]:
    dialect = _dialect(body)
    refuse_if_too_many(_breaks(body, dialect.delimiter))
    try:
        return list(csv.reader(StringIO(body, newline=""), dialect))
    except csv.Error as broken:
        raise DocumentUnreadableError("that table could not be read") from broken


def extract_csv(data: bytes) -> Document:
    units = counted(
        TextUnit(id=f"cell:{row}:{column}", text=value)
        for row, values in enumerate(_rows(_decode(data).body))
        for column, value in enumerate(values)
    )
    return Document(kind="csv", units=units)


def rebuild_csv(data: bytes, translations: dict[str, str]) -> bytes:
    decoded = _decode(data)
    out = StringIO(newline="")
    writer = csv.writer(
        out,
        _dialect(decoded.body),
        lineterminator="\r\n" if "\r\n" in decoded.body else "\n",
    )
    for row, values in enumerate(_rows(decoded.body)):
        writer.writerow(
            [
                translations.get(f"cell:{row}:{column}", value)
                for column, value in enumerate(values)
            ]
        )
    return _encode(out.getvalue(), decoded.bom)
