"""Reading the text out of a Word document.

A `.docx` is a zip of XML. The text lives in `word/document.xml` as `<w:t>` elements,
and this module's whole job is to turn those into paragraphs — because a paragraph
is the smallest thing a translator can be given that still makes sense.

This is also the answer to "why not `python-docx`". The hard part here is not
opening the archive, it is that Word splits one sentence across several `<w:r>` runs
for reasons that have nothing to do with meaning — a spell-check mark, a single
italic word, a stray formatting change from a paste. A library hands those runs over
one at a time just as faithfully as `zipfile` does. Translating them separately means
translating syllables.
"""

import xml.etree.ElementTree as ElementTree
import zipfile
from io import BytesIO
from typing import Iterator

from app.core.errors import DocumentUnreadableError
from app.services.documents import officexml, safe_zip
from app.services.documents.limits import MAX_XML_PART_BYTES, counted
from app.services.documents.model import Document, TextUnit

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_PARAGRAPH = f"{_W}p"
_TEXT = f"{_W}t"
_HYPERLINK = f"{_W}hyperlink"
_XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"

_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"

_MAIN_PART = "word/document.xml"

_EXTRA_PREFIXES = ("word/header", "word/footer", "word/footnotes", "word/endnotes")


def _parts(archive: zipfile.ZipFile) -> list[str]:
    """The XML parts holding text, main body first and the rest in a fixed order.

    Sorted rather than left in archive order: unit ids are built from position, and
    a position is only an address if the same file always yields the same one.
    """
    names = set(archive.namelist())
    if _MAIN_PART not in names:
        raise DocumentUnreadableError("that document has no text part")
    extra = sorted(
        name
        for name in names
        if name.startswith(_EXTRA_PREFIXES) and name.endswith(".xml")
    )
    return [_MAIN_PART, *extra]


def _walk(element: ElementTree.Element) -> Iterator[ElementTree.Element]:
    """Every paragraph under this element, in document order, except the spare copies.

    `mc:AlternateContent` is how Word writes one thing twice: `mc:Choice` holds the
    modern drawing and `mc:Fallback` the same shape again in the 2007 syntax, so the
    caption of a single text box is in the file two times. Read both and the document
    is translated twice and **billed** twice, for one visible sentence.

    `Fallback` is the copy to drop rather than `Choice`: every Word since 2010 renders
    `Choice`, and dropping it would mean translating the copy nobody sees.

    ponytail: the dropped copy therefore keeps its original words, so a reader on
    Word 2007 sees that one caption untranslated. Applying the translation to both
    would mean pairing the two subtrees up, and a pairing rule that guesses wrong
    writes one shape's caption into another.

    Written here rather than with `iter` because `iter` cannot be told to leave a
    subtree alone, and unlike `officexml.texts` this one descends **into** what it
    yields: a text box holds paragraphs inside a paragraph, and those are units too.
    """
    for child in element:
        if child.tag == _FALLBACK:
            continue
        if child.tag == _PARAGRAPH:
            yield child
        yield from _walk(child)


def paragraphs(
    root: ElementTree.Element, part: str
) -> Iterator[tuple[str, ElementTree.Element, list[ElementTree.Element]]]:
    """(address, the paragraph, the `<w:t>` elements that make it up), in order.

    Shared with rebuilding rather than reimplemented there, which is what makes an
    address mean the same thing when the translation is put back as it did when the
    text came out. Both directions walk the file the same way and count the same
    things; two similar walks would only have to agree, and eventually would not.

    Tables and text boxes need no special handling: their paragraphs are paragraphs,
    and the walk reaches them wherever they are nested.
    """
    for index, paragraph in enumerate(_walk(root)):
        yield (
            f"{part}:p:{index}",
            paragraph,
            list(officexml.texts(paragraph, _TEXT, skip=(_PARAGRAPH, _FALLBACK))),
        )


def _joined(elements: list[ElementTree.Element]) -> str:
    """The runs of one paragraph, stitched back into the sentence Word took apart.

    ponytail: `<w:br/>` and `<w:tab/>` are dropped, so an address written as three
    lines inside one paragraph reaches the model as one run-on line. The document
    itself keeps them — rebuilding only ever rewrites the contents of `<w:t>`, never
    the elements around it — so this costs a little context, not a line break. Giving
    them to the model as "\\n" would be worse: the translation would come back with a
    newline inside a `<w:t>`, where Word renders nothing at all.
    """
    return "".join(element.text or "" for element in elements)


def extract(data: bytes) -> Document:
    try:
        with safe_zip.archive(data) as archive:
            units = counted(
                TextUnit(id=unit_id, text=_joined(elements))
                for part in _parts(archive)
                for unit_id, _, elements in paragraphs(
                    officexml.parse(safe_zip.read(archive, part, MAX_XML_PART_BYTES)), part
                )
            )
    except (zipfile.BadZipFile, ElementTree.ParseError, KeyError, OSError) as broken:
        raise DocumentUnreadableError("that document could not be read") from broken
    return Document(kind="docx", units=units)


def _target(
    paragraph: ElementTree.Element, elements: list[ElementTree.Element]
) -> ElementTree.Element:
    """The run that receives the translation: the first one that is not a link.

    Not simply the first run, because a paragraph that opens with a link — "**our
    site** — details there" — would then have the whole sentence put inside
    `<w:hyperlink>`, and every word of it would come out blue, underlined and
    clickable. That is not a formatting blemish: it tells the reader that the entire
    paragraph leads somewhere, which the original never said.

    A paragraph that is *nothing but* a link keeps the link, because there the
    original did say it.

    ponytail: the link's own runs are emptied like any others, so the words that
    carried the URL are no longer visible and the link stops being reachable. The
    address itself is untouched in the relationships part. Dividing a translation
    between linked and unlinked runs would mean guessing which French words replace
    the Ukrainian ones that were underlined — the same guess this module refuses to
    make about bold.
    """
    linked = {
        id(element)
        for link in paragraph.iter(_HYPERLINK)
        for element in officexml.texts(link, _TEXT, skip=(_PARAGRAPH, _FALLBACK))
    }
    return next((element for element in elements if id(element) not in linked), elements[0])


def _apply(root: ElementTree.Element, part: str, translations: dict[str, str]) -> bool:
    """Put the translations into this part. True if anything changed.

    The whole paragraph goes into one `<w:t>` and the others are emptied.
    The alternative is to divide the translation among the runs it came from, and
    there is no honest way to do that: the runs are where Word happened to break the
    sentence, one bold word in Ukrainian is a different number of characters — and
    often a different word order — in French, and a wrong guess puts the bold on the
    wrong word. Emptying the rest keeps every run, so the paragraph's style, its
    numbering and its place in a table are untouched; what changes is which run
    carries the words.

    `xml:space="preserve"` is set because a translation may legitimately begin or
    end with a space, and Word drops those without it — which would quietly join two
    sentences that were separated in the source.
    """
    changed = False
    for unit_id, paragraph, elements in paragraphs(root, part):
        translated = translations.get(unit_id)
        if translated is None or not elements:
            continue
        target = _target(paragraph, elements)
        target.set(_XML_SPACE, "preserve")
        target.text = translated
        for element in elements:
            if element is not target:
                element.text = ""
        changed = True
    return changed


def rebuild(data: bytes, translations: dict[str, str]) -> bytes:
    """The same document with the translated paragraphs in it.

    Every entry of the source archive is copied, and only the parts that actually
    received a translation are rewritten. This is not an optimisation. A `.docx`
    holds its styles, fonts, numbering, images, relationships and content types in
    separate entries, and a rebuild that writes only the XML it understood produces
    a file that opens as unstyled text with the pictures gone — while looking, from
    the code's side, like it worked.

    A unit with no translation keeps its original words. That is what makes a
    partly-failed document possible: a paragraph the model never returned is still
    there in the language it was written in, which is worth more than no file.
    """
    try:
        with safe_zip.archive(data) as source:
            rewritten: dict[str, bytes] = {}
            for part in _parts(source):
                raw = safe_zip.read(source, part, MAX_XML_PART_BYTES)
                root = officexml.parse(raw)
                if _apply(root, part, translations):
                    rewritten[part] = officexml.serialize(root, raw)
        return officexml.repack(data, rewritten)
    except (zipfile.BadZipFile, ElementTree.ParseError, KeyError, OSError) as broken:
        raise DocumentUnreadableError("that document could not be rebuilt") from broken
