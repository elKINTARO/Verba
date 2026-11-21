import asyncio
from collections.abc import Iterable

from lingua import Language, LanguageDetectorBuilder

_LANGUAGES = {
    Language.UKRAINIAN,
    Language.FRENCH,
    Language.ENGLISH,
    Language.SPANISH,
    Language.GERMAN,
    Language.POLISH,
    Language.RUSSIAN,
    Language.ITALIAN,
    Language.DUTCH,
    Language.TURKISH,
    Language.ROMANIAN,
    Language.ARABIC,
}
_detector = LanguageDetectorBuilder.from_languages(*_LANGUAGES).build()

_TIE_MARGIN = 0.15

# A greeting of a word or two is too little for statistics: lingua gives "Hello"
# 0.36 Italian, 0.26 Spanish and 0.16 English. Below this many words, and while
# the winner is this unsure, a language the writer knows is preferred whenever
# lingua still counts it a real candidate.
_SHORT_WORDS = 3
_UNSURE = 0.5
_CANDIDATE = 0.1


def _decide(text: str, fallback: str, known: frozenset[str] = frozenset()) -> str:
    values = _detector.compute_language_confidence_values(text)
    if not values or values[0].value == 0:
        return fallback
    top = values[0].language.iso_code_639_1.name.lower()
    mine = known | {fallback}
    if top not in mine and values[0].value < _UNSURE and len(text.split()) <= _SHORT_WORDS:
        for value in values:
            code = value.language.iso_code_639_1.name.lower()
            if code in mine and value.value >= _CANDIDATE:
                return code
    if len(values) > 1 and values[0].value - values[1].value < _TIE_MARGIN:
        runner_up = values[1].language.iso_code_639_1.name.lower()
        if fallback in (top, runner_up):
            return fallback
    return top


async def detect_language(text: str, fallback: str, known: Iterable[str] = ()) -> str:
    """Detect the message language among the supported set.

    `fallback` is the sender's own reading language. It is used both when lingua
    cannot decide at all (emoji, digits, text too short) and to break a near-tie.

    The tie-break exists because uk and ru share an alphabet and many short words:
    without it a Ukrainian "Добре" was labelled Russian, and the reader saw
    "Translated from RU" on their colleague's Ukrainian message.

    `known` is the other languages the writer said they understand. A very short
    text that lingua cannot place with confidence is taken to be in one of the
    writer's languages when lingua rates that language a real candidate: the
    colleague who understands English and writes "Hello" wrote English, not the
    Italian lingua guessed first.
    """
    return await asyncio.to_thread(_decide, text, fallback, frozenset(known))
