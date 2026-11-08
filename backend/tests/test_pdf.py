from io import BytesIO

import pytest
from pypdf import PdfWriter

from app.core.errors import DocumentUnreadableError
from app.services.documents.pdf import extract
from pdfs import pdf_with


def texts(data: bytes) -> list[str]:
    return [unit.text for unit in extract(data).units]


def test_a_wrapped_sentence_is_one_paragraph_not_two_lines():
    data = pdf_with(["The parties agreed", "to the following terms"])

    assert texts(data) == ["The parties agreed to the following terms"]


def test_a_blank_line_starts_a_new_paragraph():
    data = pdf_with(["First paragraph", "", "Second paragraph"])

    assert texts(data) == ["First paragraph", "Second paragraph"]


def test_a_wide_vertical_gap_also_starts_a_new_paragraph():
    data = pdf_with(["First paragraph", "", "", "Second paragraph"])

    assert texts(data) == ["First paragraph", "Second paragraph"]


def test_every_page_is_read():
    data = pdf_with(["Page one"], ["Page two"])

    assert texts(data) == ["Page one", "Page two"]


def test_addresses_say_which_page_and_which_paragraph():
    data = pdf_with(["First", "", "Second"], ["Third"])

    assert [unit.id for unit in extract(data).units] == [
        "page:0:block:0",
        "page:0:block:1",
        "page:1:block:0",
    ]


def test_the_same_file_always_yields_the_same_addresses():
    data = pdf_with(["First", "", "Second"], ["Third"])

    assert [u.id for u in extract(data).units] == [u.id for u in extract(data).units]


def test_a_scan_is_refused_rather_than_returned_empty():
    with pytest.raises(DocumentUnreadableError):
        extract(pdf_with([]))


def test_the_refusal_for_a_scan_says_it_is_a_picture():
    with pytest.raises(DocumentUnreadableError) as refusal:
        extract(pdf_with([]))

    assert "picture" in str(refusal.value)


def test_a_pdf_holding_only_page_numbers_is_still_a_scan():
    with pytest.raises(DocumentUnreadableError):
        extract(pdf_with(["1"], ["2"]))


def test_something_that_is_not_a_pdf_is_refused():
    with pytest.raises(DocumentUnreadableError):
        extract(b"not a pdf at all")


def test_the_result_is_a_pdf_document():
    assert extract(pdf_with(["Hello"])).kind == "pdf"


def test_there_is_no_way_to_write_a_pdf_back():
    from app.services.documents import pdf

    assert not hasattr(pdf, "rebuild")


def test_a_pdf_locked_only_against_editing_is_still_read():
    writer = PdfWriter(clone_from=BytesIO(pdf_with(["The parties agreed"])))
    writer.encrypt(user_password="", owner_password="owner-secret", algorithm="AES-256")
    locked = BytesIO()
    writer.write(locked)

    assert texts(locked.getvalue()) == ["The parties agreed"]
