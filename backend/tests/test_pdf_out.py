import zipfile
from io import BytesIO

from app.services import media
from app.services.documents import docx, pdf, pdf_out
from pdfs import pdf_with


def texts(data: bytes) -> list[str]:
    return [unit.text for unit in docx.extract(data).units]


def test_the_result_is_a_real_word_file_and_not_merely_named_one():
    result = pdf_out.rebuild(pdf_with(["Hello"]), {})

    assert media.sniff(result) == media.DOCX
    assert texts(result) == ["Hello"]


def test_the_translation_of_each_paragraph_is_what_the_file_holds():
    data = pdf_with(["First", "", "Second"])

    result = pdf_out.rebuild(data, {"page:0:block:0": "Перший", "page:0:block:1": "Другий"})

    assert texts(result) == ["Перший", "Другий"]


def test_a_paragraph_with_no_translation_keeps_its_own_words():
    data = pdf_with(["First", "", "Second"])

    result = pdf_out.rebuild(data, {"page:0:block:1": "Другий"})

    assert texts(result) == ["First", "Другий"]


def test_the_number_of_paragraphs_equals_the_number_of_blocks():
    data = pdf_with(["First", "", "Second"], ["Third"])

    assert len(docx.extract(pdf_out.rebuild(data, {})).units) == len(pdf.extract(data).units)


def test_a_page_break_separates_the_pages_of_the_original():
    data = pdf_with(["Page one"], ["Page two"])

    body = zipfile.ZipFile(BytesIO(pdf_out.rebuild(data, {}))).read("word/document.xml")

    assert body.count(b'w:type="page"') == 1


def test_the_page_break_does_not_add_an_empty_paragraph():
    data = pdf_with(["Page one"], ["Page two"])

    assert texts(pdf_out.rebuild(data, {})) == ["Page one", "Page two"]


def test_a_single_page_document_has_no_page_break():
    body = zipfile.ZipFile(
        BytesIO(pdf_out.rebuild(pdf_with(["Only page"]), {}))
    ).read("word/document.xml")

    assert b'w:type="page"' not in body


def test_a_translation_holding_xml_characters_does_not_break_the_file():
    result = pdf_out.rebuild(pdf_with(["Terms"]), {"page:0:block:0": 'Ціна < 5 & "знижка"'})

    assert texts(result) == ['Ціна < 5 & "знижка"']


def test_a_control_character_from_the_pdf_does_not_break_the_file():
    result = pdf_out.rebuild(pdf_with(["Terms"]), {"page:0:block:0": "Умо\x07ви"})

    assert texts(result) == ["Умови"]


def test_leading_and_trailing_spaces_in_a_translation_survive():
    result = pdf_out.rebuild(pdf_with(["Terms"]), {"page:0:block:0": " Умови "})
    body = zipfile.ZipFile(BytesIO(result)).read("word/document.xml")

    assert texts(result) == [" Умови "]
    assert b'xml:space="preserve"' in body


def test_the_file_carries_the_three_parts_word_needs_to_open_it():
    result = pdf_out.rebuild(pdf_with(["Hello"]), {})

    assert zipfile.ZipFile(BytesIO(result)).namelist() == [
        "[Content_Types].xml",
        "_rels/.rels",
        "word/document.xml",
    ]


def test_the_page_is_a4_rather_than_the_letter_size_word_would_default_to():
    body = zipfile.ZipFile(BytesIO(pdf_out.rebuild(pdf_with(["Hello"]), {}))).read(
        "word/document.xml"
    )

    assert b'w:w="11906"' in body


def test_the_result_announces_itself_as_a_word_file():
    assert pdf_out.OUTPUT_CONTENT_TYPE == media.DOCX
    assert pdf_out.OUTPUT_EXTENSION == ".docx"
