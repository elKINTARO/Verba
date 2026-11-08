import typing

import pytest

from app.schemas.user import ReadingLanguage
from app.services.phone_auth import _CODE_DIGITS
from app.services.sms.text import SEGMENT_LIMIT, _CODE_SMS, build_code_sms

LANGUAGES = list(typing.get_args(ReadingLanguage))
CODE = "4" * _CODE_DIGITS


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_shipped_language_has_its_own_text(language):
    assert language in _CODE_SMS
    assert _CODE_SMS[language].strip()


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_text_carries_the_code(language):
    assert CODE in build_code_sms(CODE, language)


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_text_fits_one_sms_segment(language):
    assert len(build_code_sms(CODE, language)) <= SEGMENT_LIMIT


@pytest.mark.parametrize("language", LANGUAGES)
def test_no_language_was_left_as_the_english_text(language):
    if language == "en":
        return
    assert _CODE_SMS[language] != _CODE_SMS["en"], f"{language} still reads as English"


@pytest.mark.parametrize("absent", [None, "", "pt", "zz"])
def test_a_language_we_cannot_write_still_gets_its_code(absent):
    assert build_code_sms(CODE, absent) == build_code_sms(CODE, "en")
