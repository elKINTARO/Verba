from typing import get_args

from app.schemas.user import ReadingLanguage
from app.services.push import NEW_MESSAGE, NEW_REPORT, VOICE_MESSAGE
from app.services.translation.detect import _LANGUAGES
from app.services.translation.prompts import LANG_NAMES

_ACCEPTED = set(get_args(ReadingLanguage))


def test_every_accepted_language_has_a_name_for_the_prompt():
    assert _ACCEPTED == set(LANG_NAMES)


def test_every_accepted_language_can_be_detected():
    assert _ACCEPTED == {lang.iso_code_639_1.name.lower() for lang in _LANGUAGES}


def test_every_accepted_language_has_its_own_push_notification():
    assert _ACCEPTED == set(NEW_MESSAGE)


def test_every_accepted_language_has_its_own_report_push_for_administrators():
    assert _ACCEPTED == set(NEW_REPORT)


def test_every_accepted_language_has_its_own_word_for_a_voice_message():
    assert _ACCEPTED == set(VOICE_MESSAGE)
