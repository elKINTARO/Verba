import asyncio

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


def _decide(text: str, fallback: str) -> str:
    values = _detector.compute_language_confidence_values(text)
    if not values or values[0].value == 0:
        return fallback
    top = values[0].language.iso_code_639_1.name.lower()
    if len(values) > 1 and values[0].value - values[1].value < _TIE_MARGIN:
        runner_up = values[1].language.iso_code_639_1.name.lower()
        if fallback in (top, runner_up):
            return fallback
    return top


async def detect_language(text: str, fallback: str) -> str:
    """Detect the message language among the supported set.

    `fallback` is the sender's own reading language. It is used both when lingua
    cannot decide at all (emoji, digits, text too short) and to break a near-tie.

    The tie-break exists because uk and ru share an alphabet and many short words:
    without it a Ukrainian "Добре" was labelled Russian, and the reader saw
    "Translated from RU" on their colleague's Ukrainian message.
    """
    return await asyncio.to_thread(_decide, text, fallback)
