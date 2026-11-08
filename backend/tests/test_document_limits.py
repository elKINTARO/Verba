import pytest

from app.core.errors import DocumentTooLargeError, UnsupportedFileError
from app.services.attachments import ACCEPTED
from app.services.documents import limits


def test_every_translatable_type_is_a_type_we_actually_accept():
    assert set(limits.TRANSLATABLE) <= set(ACCEPTED)


def test_an_image_is_refused_by_its_type_alone():
    with pytest.raises(UnsupportedFileError):
        limits.parser_for("image/jpeg")


def test_the_refusal_does_not_say_the_file_was_rejected_at_the_door():
    with pytest.raises(UnsupportedFileError) as refusal:
        limits.parser_for("image/png")

    assert "translated" in str(refusal.value)


def test_each_readable_type_names_its_parser():
    assert limits.parser_for("application/pdf") == "pdf"
    assert limits.parser_for("text/plain") == "text"
    assert limits.parser_for("text/csv") == "csv"


def test_a_document_at_the_ceiling_is_allowed_through():
    limits.refuse_if_too_big(limits.MAX_UNITS, limits.MAX_CHARACTERS)


def test_too_much_text_is_refused_even_when_it_is_few_paragraphs():
    with pytest.raises(DocumentTooLargeError):
        limits.refuse_if_too_big(units=1, characters=limits.MAX_CHARACTERS + 1)


def test_too_many_paragraphs_are_refused_even_when_each_is_tiny():
    with pytest.raises(DocumentTooLargeError):
        limits.refuse_if_too_big(units=limits.MAX_UNITS + 1, characters=10)


def test_being_too_big_to_translate_is_not_the_same_code_as_being_too_big_to_upload():
    assert DocumentTooLargeError.code != "file_too_large"
    assert DocumentTooLargeError.status == 413
