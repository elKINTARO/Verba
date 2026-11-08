import re
import xml.etree.ElementTree as ElementTree
import zipfile
from io import BytesIO
from typing import Iterator

from app.core.errors import DocumentUnreadableError
from app.services.documents import officexml, safe_zip
from app.services.documents.limits import MAX_XML_PART_BYTES, counted
from app.services.documents.model import Document, TextUnit

_S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_SHARED_ITEM = f"{_S}si"
_INLINE_ITEM = f"{_S}is"
_TEXT = f"{_S}t"
_PHONETIC = f"{_S}rPh"
_XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"

_WORKBOOK = "xl/workbook.xml"
_SHARED_STRINGS = "xl/sharedStrings.xml"
_SHEETS = "xl/worksheets/"
_INLINE_STRING = re.compile(rb"<(?:[A-Za-z_][\w.-]*:)?is[\s/>]")


def _parts(archive: zipfile.ZipFile) -> list[str]:
    names = set(archive.namelist())
    if _WORKBOOK not in names:
        raise DocumentUnreadableError("that workbook has no contents")
    shared = [_SHARED_STRINGS] if _SHARED_STRINGS in names else []
    sheets = sorted(
        name for name in names if name.startswith(_SHEETS) and name.endswith(".xml")
    )
    return [*shared, *sheets]


def _texts(archive: zipfile.ZipFile) -> Iterator[tuple[str, bytes]]:
    """(part, its bytes) for every part that can hold a word, and no others.

    A sheet keeps its words in the shared strings and only numbers, dates and
    formulas in its own cells — unless a cell is an inline string, which is rare. So
    a sheet with no `<is>` in it is never parsed at all. That is not a speed-up for
    its own sake: a data export of a hundred thousand numeric cells is several
    hundred thousand elements, and building that tree would refuse an ordinary
    spreadsheet as too big for the sake of cells nobody could translate.
    """
    for part in _parts(archive):
        if part == _SHARED_STRINGS or safe_zip.contains(archive, part, _INLINE_STRING):
            yield part, safe_zip.read(archive, part, MAX_XML_PART_BYTES)


def _container(part: str) -> tuple[str, str]:
    """What holds a piece of text in this part, and what to call it in an address."""
    if part == _SHARED_STRINGS:
        return _SHARED_ITEM, "si"
    return _INLINE_ITEM, "is"


def cells(
    root: ElementTree.Element, part: str
) -> Iterator[tuple[str, list[ElementTree.Element]]]:
    """(address, the `<t>` elements that make it up) for each string, in order.

    Shared with rebuilding rather than reimplemented there, so an address means the
    same thing going out as coming back.

    One string may be several `<t>` elements: Excel splits a cell into runs when part
    of it is formatted differently, exactly as Word splits a paragraph. Joined for
    the same reason — half a sentence is not a translatable thing.
    """
    tag, label = _container(part)
    for index, item in enumerate(root.iter(tag)):
        yield f"{part}:{label}:{index}", list(
            officexml.texts(item, _TEXT, skip=(_PHONETIC,))
        )


def extract(data: bytes) -> Document:
    try:
        with safe_zip.archive(data) as archive:
            units = counted(
                TextUnit(id=unit_id, text="".join(e.text or "" for e in elements))
                for part, raw in _texts(archive)
                for unit_id, elements in cells(officexml.parse(raw), part)
            )
    except (zipfile.BadZipFile, ElementTree.ParseError, KeyError, OSError) as broken:
        raise DocumentUnreadableError("that workbook could not be read") from broken
    return Document(kind="xlsx", units=units)


def _apply(root: ElementTree.Element, part: str, translations: dict[str, str]) -> bool:
    """Put the translations into this part. True if anything changed.

    The whole string goes into its first `<t>` and the rest are emptied, for the same
    reason as in Word: the runs are where the formatting changed, and no honest rule
    says which word of a French translation should inherit the red one from the
    Ukrainian.

    Nothing outside `<si>` and `<is>` is touched, which is what keeps a spreadsheet a
    spreadsheet. Formulas, numbers and dates live in `<f>` and `<v>` and are never
    visited — and `<v>` in a text cell is the *index* into the shared strings, so
    rewriting it would not garble a word, it would point the cell at a different one.
    """
    changed = False
    for unit_id, elements in cells(root, part):
        translated = translations.get(unit_id)
        if translated is None or not elements:
            continue
        first, *rest = elements
        first.set(_XML_SPACE, "preserve")
        first.text = translated
        for element in rest:
            element.text = ""
        changed = True
    return changed


def rebuild(data: bytes, translations: dict[str, str]) -> bytes:
    try:
        with safe_zip.archive(data) as source:
            rewritten: dict[str, bytes] = {}
            for part, raw in _texts(source):
                root = officexml.parse(raw)
                if _apply(root, part, translations):
                    rewritten[part] = officexml.serialize(root, raw)
        return officexml.repack(data, rewritten)
    except (zipfile.BadZipFile, ElementTree.ParseError, KeyError, OSError) as broken:
        raise DocumentUnreadableError("that workbook could not be rebuilt") from broken
