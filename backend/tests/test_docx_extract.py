import zipfile
from io import BytesIO

import pytest

from app.core.errors import DocumentUnreadableError
from app.services.documents.docx import extract

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def document_xml(body: str) -> str:
    return f'<w:document {W}><w:body>{body}</w:body></w:document>'


def run(text: str) -> str:
    return f'<w:r><w:t xml:space="preserve">{text}</w:t></w:r>'


def paragraph(*runs: str) -> str:
    return f"<w:p>{''.join(runs)}</w:p>"


def docx(body: str, **extra_parts: str) -> bytes:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", document_xml(body))
        for name, xml in extra_parts.items():
            archive.writestr(name.replace("__", "/").replace("_xml", ".xml"), xml)
    return buffer.getvalue()


def texts(data: bytes) -> list[str]:
    return [unit.text for unit in extract(data).units]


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


def test_one_sentence_split_across_five_runs_is_one_unit():
    data = docx(
        paragraph(
            run("Сторони "),
            run("домов"),
            run("ились "),
            run("про "),
            run("таке"),
        )
    )

    assert texts(data) == ["Сторони домовились про таке"]


def test_two_paragraphs_stay_two_units():
    data = docx(paragraph(run("Перший")) + paragraph(run("Другий")))

    assert texts(data) == ["Перший", "Другий"]


def test_an_empty_paragraph_keeps_its_place():
    data = docx(paragraph(run("Перший")) + "<w:p/>" + paragraph(run("Третій")))

    assert texts(data) == ["Перший", "", "Третій"]


def test_spacing_inside_a_run_is_kept_exactly():
    data = docx(paragraph(run("  Сторони  "), run("домовились ")))

    assert texts(data) == ["  Сторони  домовились "]


def test_paragraphs_inside_a_table_are_found():
    table = (
        f"<w:tbl><w:tr><w:tc>{paragraph(run('Найменування'))}</w:tc>"
        f"<w:tc>{paragraph(run('Ціна'))}</w:tc></w:tr></w:tbl>"
    )

    assert texts(docx(table)) == ["Найменування", "Ціна"]


def test_a_paragraph_inside_a_text_box_is_its_own_unit_and_not_also_the_outer_one():
    inner = paragraph(run("У рамці"))
    outer = f"<w:p><w:r><w:t>Назовні</w:t><w:txbxContent>{inner}</w:txbxContent></w:r></w:p>"

    assert texts(docx(outer)) == ["Назовні", "У рамці"]


def test_formatting_marks_are_not_mistaken_for_text():
    data = docx(paragraph("<w:r><w:rPr><w:b/></w:rPr><w:t>Жирне</w:t></w:r>"))

    assert texts(data) == ["Жирне"]


def test_addresses_are_unique_and_say_which_part_they_came_from():
    data = docx(paragraph(run("Перший")) + paragraph(run("Другий")))

    assert [unit.id for unit in extract(data).units] == [
        "word/document.xml:p:0",
        "word/document.xml:p:1",
    ]


def test_a_header_is_read_as_well_as_the_body():
    data = docx(
        paragraph(run("Тіло")),
        word__header1_xml=document_xml(paragraph(run("Конфіденційно"))),
    )

    assert texts(data) == ["Тіло", "Конфіденційно"]


def test_a_footnote_is_read_too():
    data = docx(
        paragraph(run("Тіло")),
        word__footnotes_xml=document_xml(paragraph(run("Виноска"))),
    )

    assert texts(data) == ["Тіло", "Виноска"]


def test_the_body_comes_first_whatever_order_the_archive_is_in():
    data = docx(
        paragraph(run("Тіло")),
        word__header1_xml=document_xml(paragraph(run("Шапка"))),
        word__footer1_xml=document_xml(paragraph(run("Підвал"))),
    )

    assert texts(data) == ["Тіло", "Підвал", "Шапка"]


def test_the_same_file_always_yields_the_same_addresses():
    data = docx(
        paragraph(run("Тіло")),
        word__header1_xml=document_xml(paragraph(run("Шапка"))),
        word__footer1_xml=document_xml(paragraph(run("Підвал"))),
    )

    assert [u.id for u in extract(data).units] == [u.id for u in extract(data).units]


def test_something_that_is_not_a_zip_is_refused_as_unreadable():
    with pytest.raises(DocumentUnreadableError):
        extract(b"not a zip at all")


def test_a_zip_without_a_word_document_is_refused():
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("hello.txt", "hi")

    with pytest.raises(DocumentUnreadableError):
        extract(buffer.getvalue())


def test_broken_xml_is_refused_rather_than_half_read():
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("word/document.xml", f"<w:document {W}><w:body><w:p>")

    with pytest.raises(DocumentUnreadableError):
        extract(buffer.getvalue())


def test_the_result_is_a_docx_document():
    assert extract(docx(paragraph(run("Привіт")))).kind == "docx"


def test_a_caption_word_wrote_twice_is_read_once():
    assert texts(docx(shape("Напис", "Напис"))).count("Напис") == 1


def test_the_copy_that_is_read_is_the_one_word_actually_shows():
    assert "Сучасний" in texts(docx(shape("Сучасний", "Старий")))
    assert "Старий" not in texts(docx(shape("Сучасний", "Старий")))


def test_a_caption_is_still_found_inside_the_shape():
    assert "Напис у рамці" in texts(docx(shape("Напис у рамці", "Напис у рамці")))
