"""The parts of an Office file that are the same whatever kind of file it is.

A `.docx` and an `.xlsx` are both a zip of XML, and both are edited the same way:
find the elements holding text, change the text, put every entry back. What differs
is which elements those are — and that is all that lives in `docx.py` and `xlsx.py`.

The two functions here are the ones that are easy to get subtly wrong, which is why
they are written once rather than in each format module.
"""

import re
import threading
import xml.etree.ElementTree as ElementTree
import zipfile
from io import BytesIO
from typing import Iterator

from app.core.errors import DocumentUnreadableError
from app.services.documents import safe_zip
from app.services.documents.limits import refuse_if_too_many

XML_DECLARATION = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'

_serialising = threading.Lock()


def texts(
    element: ElementTree.Element, text_tag: str, skip: tuple[str, ...]
) -> Iterator[ElementTree.Element]:
    """Every text element under this one, without descending into `skip`.

    Both formats have somewhere the walk must not go. In Word a paragraph can hold
    a text box holding paragraphs of its own, and collecting those would translate
    the same sentence twice and write it to two places. In Excel a cell can carry
    phonetic guides, which are annotation rather than content — sweeping them in
    would append the pronunciation to the words and then save that as the cell.
    """
    for child in element:
        if child.tag in skip:
            continue
        if child.tag == text_tag:
            yield child
        else:
            yield from texts(child, text_tag, skip)


_DOCTYPE = re.compile(rb"<!doctype", re.IGNORECASE)


def parse(data: bytes) -> ElementTree.Element:
    """One part of an Office file, parsed under our own rules rather than expat's."""
    refuse_if_too_many(data.count(b"<") - data.count(b"</"))
    if b"\x00" in data:
        raise DocumentUnreadableError("a part of that document is not written in UTF-8")
    if _DOCTYPE.search(data):
        raise DocumentUnreadableError("that document declares a document type")
    try:
        return ElementTree.fromstring(data)
    except ElementTree.ParseError as broken:
        raise DocumentUnreadableError("a part of that document is not valid XML") from broken


def serialize(root: ElementTree.Element, source: bytes) -> bytes:
    """Back to XML, with the prefixes the file came in with.

    This is the one thing that silently produces a file the Office app refuses to
    open. ElementTree throws prefixes away at parse time — an element is
    `{uri}local` and nothing else — and on the way out it invents `ns0`, `ns1`.
    Namespaces do not care, and neither would Word, except that the root element of
    a real document carries `mc:Ignorable="w14 wp14"`, whose **value** is a list of
    prefix names. Rename them and that attribute points at prefixes that no longer
    exist, which is reported as unreadable content and nothing more.

    Registration is module-global in ElementTree, hence the lock: two documents
    rebuilt at once in a thread pool would otherwise write into the same map while
    the other one serialises. One document at a time costs milliseconds; getting it
    wrong costs a file nobody can open.

    The map is put back afterwards for the same reason, in time rather than in
    space. Registration has no matching unregister, so without this one person's
    file decides what prefixes every later file is written with — a document that
    calls the Word namespace `x` leaves `x` in the map, and the next document,
    belonging to somebody else, comes out written that way too. Those files are
    still valid, so nothing would report it; it is simply not true that one upload
    may change how the next one is processed.
    """
    declared = [node for _, node in ElementTree.iterparse(BytesIO(source), events=("start-ns",))]
    with _serialising:
        saved = dict(ElementTree._namespace_map)
        try:
            for prefix, uri in declared:
                ElementTree.register_namespace(prefix, uri)
            body = ElementTree.tostring(root, encoding="unicode")
        finally:
            ElementTree._namespace_map.clear()
            ElementTree._namespace_map.update(saved)
    return f"{XML_DECLARATION}\n{_redeclare(body, declared)}".encode()


def _redeclare(body: str, declared: list[tuple[str, str]]) -> str:
    """Put back the `xmlns:` declarations ElementTree threw away.

    Registering the prefixes settles what they are *called*; it does not make them
    appear. ElementTree writes a declaration only for a namespace some element or
    attribute actually uses, so `xmlns:w14` — declared on the root of every modern
    Word document and used by nothing in a simple one — does not come out the other
    side, while `mc:Ignorable="w14"` does. That pairing is the unreadable file.

    Repaired on the root's opening tag alone: everything else ElementTree writes is
    right, and the only thing it cannot be told is "keep a declaration nobody used".
    """
    end = body.index(">")
    if body[end - 1] == "/":
        end -= 1
    tag, rest = body[:end], body[end:]
    missing = [
        f' {_attribute(prefix)}="{uri}"'
        for prefix, uri in declared
        if f"{_attribute(prefix)}=" not in tag
    ]
    return f"{tag}{''.join(missing)}{rest}"


def _attribute(prefix: str) -> str:
    return f"xmlns:{prefix}" if prefix else "xmlns"


def repack(data: bytes, rewritten: dict[str, bytes]) -> bytes:
    """The same archive with some parts replaced, and everything else copied.

    Every entry is carried over, and that is not thoroughness for its own sake. An
    Office file keeps its styles, fonts, numbering, images, relationships and
    content types in separate entries; a rebuild that writes only the XML it
    understood produces a file that opens as unstyled text with the pictures gone,
    while looking from the code's side like it worked.
    """
    target = BytesIO()
    with safe_zip.archive(data) as source:
        with zipfile.ZipFile(target, "w") as rebuilt:
            safe_zip.copy_into(source, rebuilt, rewritten)
    return target.getvalue()
