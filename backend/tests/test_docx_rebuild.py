import xml.etree.ElementTree as ElementTree
import zipfile
from io import BytesIO

import pytest

from app.core.errors import DocumentUnreadableError
from app.services.documents.docx import extract, rebuild

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

REAL_ROOT_ATTRS = (
    f'xmlns:w="{W}" '
    'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" '
    'xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml" '
    'xmlns:wp14="http://schemas.microsoft.com/office/word/2010/wordprocessingDrawing" '
    'mc:Ignorable="w14 wp14"'
)


def document_xml(body: str, attrs: str = f'xmlns:w="{W}"') -> str:
    return f"<w:document {attrs}><w:body>{body}</w:body></w:document>"


def run(text: str, properties: str = "") -> str:
    return f'<w:r>{properties}<w:t xml:space="preserve">{text}</w:t></w:r>'


def paragraph(*runs: str) -> str:
    return f"<w:p>{''.join(runs)}</w:p>"


def docx(body: str, attrs: str = f'xmlns:w="{W}"', extras: dict[str, str] | None = None) -> bytes:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("_rels/.rels", "<Relationships/>")
        archive.writestr("word/styles.xml", "<w:styles/>")
        archive.writestr("word/media/image1.png", b"\x89PNG\r\n\x1a\n-not-really")
        archive.writestr("word/document.xml", document_xml(body, attrs))
        for name, content in (extras or {}).items():
            archive.writestr(name, content)
    return buffer.getvalue()


def bare_docx(document: str) -> bytes:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml", document)
    return buffer.getvalue()


def entries(data: bytes) -> list[str]:
    with zipfile.ZipFile(BytesIO(data)) as archive:
        return archive.namelist()


def entry(data: bytes, name: str) -> bytes:
    with zipfile.ZipFile(BytesIO(data)) as archive:
        return archive.read(name)


def part_text(data: bytes, name: str = "word/document.xml") -> str:
    return entry(data, name).decode()


def texts(data: bytes) -> list[str]:
    return [unit.text for unit in extract(data).units]


def test_the_translation_replaces_the_paragraph():
    source = docx(paragraph(run("Сторони "), run("домовились")))

    result = rebuild(source, {"word/document.xml:p:0": "The parties agreed"})

    assert texts(result) == ["The parties agreed"]


def test_the_translation_goes_into_the_first_run_and_the_rest_are_emptied():
    source = docx(paragraph(run("Сторони "), run("домовились")))

    body = part_text(rebuild(source, {"word/document.xml:p:0": "The parties agreed"}))

    assert body.count("<w:r>") == 2
    assert "The parties agreed" in body


def test_run_formatting_survives():
    source = docx(paragraph(run("Жирне", "<w:rPr><w:b /></w:rPr>")))

    body = part_text(rebuild(source, {"word/document.xml:p:0": "Bold"}))

    assert "<w:b" in body


def test_every_entry_of_the_source_archive_is_in_the_result():
    source = docx(paragraph(run("Привіт")))

    result = rebuild(source, {"word/document.xml:p:0": "Hello"})

    assert entries(result) == entries(source)


def test_entries_we_did_not_translate_are_copied_byte_for_byte():
    source = docx(paragraph(run("Привіт")))

    result = rebuild(source, {"word/document.xml:p:0": "Hello"})

    for name in ("[Content_Types].xml", "_rels/.rels", "word/styles.xml", "word/media/image1.png"):
        assert entry(result, name) == entry(source, name)


def test_a_part_with_no_translations_is_not_even_reserialised():
    header = document_xml("<!-- Word put this here --> " + paragraph(run("Конфіденційно")))
    source = docx(paragraph(run("Привіт")), extras={"word/header1.xml": header})

    result = rebuild(source, {"word/document.xml:p:0": "Hello"})

    assert b"<!-- Word put this here -->" in entry(result, "word/header1.xml")
    assert entry(result, "word/header1.xml") == entry(source, "word/header1.xml")


def test_a_header_can_be_translated_too():
    header = document_xml(paragraph(run("Конфіденційно")))
    source = docx(paragraph(run("Привіт")), extras={"word/header1.xml": header})

    result = rebuild(source, {"word/header1.xml:p:0": "Confidential"})

    assert texts(result) == ["Привіт", "Confidential"]


def test_a_paragraph_with_no_translation_keeps_its_own_words():
    source = docx(paragraph(run("Перший")) + paragraph(run("Другий")))

    result = rebuild(source, {"word/document.xml:p:1": "Second"})

    assert texts(result) == ["Перший", "Second"]


def test_an_address_that_belongs_to_no_paragraph_changes_nothing():
    source = docx(paragraph(run("Привіт")))

    result = rebuild(source, {"word/document.xml:p:99": "Nowhere"})

    assert texts(result) == ["Привіт"]


def test_translating_nothing_leaves_the_document_as_it_was():
    source = docx(paragraph(run("Привіт")) + paragraph(run("Бувай")))

    assert texts(rebuild(source, {})) == texts(source)


def test_the_addresses_read_out_are_the_addresses_written_back():
    source = docx(paragraph(run("Перший")) + paragraph(run("Другий")))
    translations = {unit.id: unit.text.upper() for unit in extract(source).units}

    assert texts(rebuild(source, translations)) == ["ПЕРШИЙ", "ДРУГИЙ"]


def test_a_translation_may_begin_and_end_with_a_space():
    source = docx(paragraph("<w:r><w:t>Привіт</w:t></w:r>"))

    result = rebuild(source, {"word/document.xml:p:0": " Hello "})

    assert 'xml:space="preserve"' in part_text(result)
    assert texts(result) == [" Hello "]


def test_the_run_that_receives_the_translation_is_told_to_keep_its_spaces():
    source = docx(paragraph("<w:r><w:t>Привіт</w:t></w:r>"))

    assert 'xml:space' not in part_text(source)
    assert 'xml:space="preserve"' in part_text(rebuild(source, {"word/document.xml:p:0": "Hi"}))


def test_the_prefixes_a_real_document_declares_are_still_there_afterwards():
    source = docx(paragraph(run("Привіт")), attrs=REAL_ROOT_ATTRS)

    body = part_text(rebuild(source, {"word/document.xml:p:0": "Hello"}))

    for prefix, uri in (
        ("w", W),
        ("mc", "http://schemas.openxmlformats.org/markup-compatibility/2006"),
        ("w14", "http://schemas.microsoft.com/office/word/2010/wordml"),
        ("wp14", "http://schemas.microsoft.com/office/word/2010/wordprocessingDrawing"),
    ):
        assert f'xmlns:{prefix}="{uri}"' in body


def test_mc_ignorable_still_names_prefixes_that_exist():
    source = docx(paragraph(run("Привіт")), attrs=REAL_ROOT_ATTRS)

    body = part_text(rebuild(source, {"word/document.xml:p:0": "Hello"}))
    ignorable = body.split('mc:Ignorable="')[1].split('"')[0]

    for prefix in ignorable.split():
        assert f"xmlns:{prefix}=" in body


def test_a_namespace_nobody_here_has_heard_of_survives():
    attrs = f'xmlns:w="{W}" xmlns:zz="urn:some:vendor:extension"'
    source = docx(paragraph(run("Привіт")), attrs=attrs)

    body = part_text(rebuild(source, {"word/document.xml:p:0": "Hello"}))

    assert 'xmlns:zz="urn:some:vendor:extension"' in body


def test_the_result_can_be_read_again():
    source = docx(paragraph(run("Привіт")) + paragraph(run("Бувай")))

    once = rebuild(source, {"word/document.xml:p:0": "Hello"})
    twice = rebuild(once, {"word/document.xml:p:1": "Goodbye"})

    assert texts(twice) == ["Hello", "Goodbye"]


MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"
WPS = "http://schemas.microsoft.com/office/word/2010/wordprocessingShape"
VML = "urn:schemas-microsoft-com:vml"


def shape(modern: str, old: str) -> str:
    """A text box as Word writes it: the same caption twice, in two syntaxes."""
    return (
        f'<w:p><w:r><mc:AlternateContent xmlns:mc="{MC}" xmlns:wps="{WPS}" xmlns:v="{VML}">'
        f'<mc:Choice Requires="wps"><wps:txbx><w:txbxContent>{paragraph(run(modern))}'
        f"</w:txbxContent></wps:txbx></mc:Choice>"
        f"<mc:Fallback><v:shape><v:textbox><w:txbxContent>{paragraph(run(old))}"
        f"</w:txbxContent></v:textbox></v:shape></mc:Fallback>"
        f"</mc:AlternateContent></w:r></w:p>"
    )


def hyperlink(*runs: str) -> str:
    return f'<w:hyperlink r:id="rId1" xmlns:r="urn:rels">{"".join(runs)}</w:hyperlink>'


def linked_part(data: bytes) -> str:
    return part_text(data).split("</w:hyperlink>")[0]


def test_a_paragraph_that_begins_with_a_link_does_not_become_one():
    source = docx(paragraph(hyperlink(run("наш сайт")), run(" — детальніше там")))

    result = rebuild(source, {"word/document.xml:p:0": "our site — details there"})

    assert "our site — details there" not in linked_part(result)
    assert texts(result) == ["our site — details there"]


def test_a_paragraph_that_is_nothing_but_a_link_keeps_it():
    source = docx(paragraph(hyperlink(run("наш сайт"))))

    result = rebuild(source, {"word/document.xml:p:0": "our site"})

    assert "our site" in linked_part(result)


def test_the_old_copy_of_a_shape_is_left_as_it_was():
    source = docx(shape("Напис", "Напис"))

    result = part_text(rebuild(source, {"word/document.xml:p:1": "Caption"}))

    assert result.count("Caption") == 1
    assert "Напис" in result.split("Fallback")[1]


def test_a_shape_caption_can_still_be_translated():
    source = docx(shape("Напис", "Напис"))

    result = rebuild(source, {"word/document.xml:p:1": "Caption"})

    assert texts(result) == ["", "Caption"]


def test_a_document_leaves_nothing_of_itself_in_the_process():
    junk = " ".join(f'xmlns:v{index}="urn:vendor:{index}"' for index in range(50))
    source = bare_docx(
        f'<w:document xmlns:w="{W}" {junk}><w:body>'
        f"<w:p><w:r><w:t>Привіт</w:t></w:r></w:p></w:body></w:document>"
    )
    before = dict(ElementTree._namespace_map)

    rebuild(source, {"word/document.xml:p:0": "Hello"})

    assert ElementTree._namespace_map == before


def test_something_that_is_not_a_document_is_refused():
    with pytest.raises(DocumentUnreadableError):
        rebuild(b"not a zip", {"word/document.xml:p:0": "Hello"})
