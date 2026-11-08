import zipfile
from io import BytesIO
from xml.sax.saxutils import escape

from app.services.documents import pdf
from app.services.documents.model import Document, clean
from app.services.media import DOCX

OUTPUT_CONTENT_TYPE = DOCX
OUTPUT_EXTENSION = ".docx"

_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_DECLARATION = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'

_CONTENT_TYPES = f"""{_DECLARATION}
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="{DOCX}.main+xml"/>
</Types>"""

_RELATIONSHIPS = f"""{_DECLARATION}
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Target="word/document.xml" \
Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"/>
</Relationships>"""

_SECTION = (
    '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
    '<w:pgMar w:top="1134" w:right="850" w:bottom="1134" w:left="1701"/></w:sectPr>'
)

_PAGE_BREAK = '<w:r><w:br w:type="page"/></w:r>'

def _paragraph(text: str, page_break: bool) -> str:
    """One paragraph, with the page break inside it rather than in one of its own.

    A break paragraph of its own would be an empty paragraph in the result — visible
    as a stray blank line, and counted as a unit by anything that reads the file
    back. Word puts the break on the first run of the new page, and so does this.
    """
    body = "" if not page_break else _PAGE_BREAK
    return (
        f"<w:p>{body}<w:r>"
        f'<w:t xml:space="preserve">{escape(clean(text))}</w:t>'
        f"</w:r></w:p>"
    )


def _document_xml(paragraphs: list[str]) -> str:
    return (
        f"{_DECLARATION}\n"
        f'<w:document xmlns:w="{_W}"><w:body>'
        f"{''.join(paragraphs)}{_SECTION}"
        f"</w:body></w:document>"
    )


def build(document: Document, translations: dict[str, str]) -> bytes:
    """A Word file holding the translated text of a PDF.

    A unit with no translation keeps its own words, exactly as when a `.docx` is
    rebuilt: a paragraph the model never returned is still worth having in the
    language it was written in.
    """
    paragraphs = []
    previous_page = None
    for unit in document.units:
        page = pdf.page_of(unit.id)
        paragraphs.append(
            _paragraph(
                translations.get(unit.id, unit.text),
                page_break=previous_page is not None and page != previous_page,
            )
        )
        previous_page = page

    target = BytesIO()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", _CONTENT_TYPES)
        archive.writestr("_rels/.rels", _RELATIONSHIPS)
        archive.writestr("word/document.xml", _document_xml(paragraphs))
    return target.getvalue()


def rebuild(data: bytes, translations: dict[str, str]) -> bytes:
    """The same signature every other format has, so the dispatcher has one shape.

    The PDF is read a second time rather than the parsed document being carried
    across. One extra parse of a file already in memory is cheap; a rebuild that
    needs a different argument from the other three is a special case every caller
    has to remember.
    """
    return build(pdf.extract(data), translations)
