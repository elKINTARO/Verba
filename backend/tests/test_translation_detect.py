from app.services.translation.detect import detect_language


async def test_detects_ukrainian():
    assert await detect_language("Привіт, як твої справи сьогодні?", "en") == "uk"


async def test_detects_german():
    assert await detect_language("Guten Morgen zusammen, wie geht es euch?", "en") == "de"


async def test_detects_english():
    assert await detect_language("Hey, are we still on for lunch tomorrow?", "uk") == "en"


async def test_undetectable_text_falls_back_to_sender_language():
    assert await detect_language("12345 :)", "pl") == "pl"


async def test_detects_russian():
    assert await detect_language("Доброе утро, коллеги", "en") == "ru"


async def test_detects_italian():
    assert await detect_language("Buongiorno a tutti, come state?", "en") == "it"


async def test_detects_dutch():
    assert await detect_language("Goedemorgen allemaal, hoe gaat het met jullie?", "en") == "nl"


async def test_detects_turkish():
    assert await detect_language("Günaydın arkadaşlar, toplantı saat kaçta?", "en") == "tr"


async def test_turkish_written_without_its_own_letters_is_still_turkish():
    assert await detect_language("Gunaydin arkadaslar, toplanti saat kacta?", "en") == "tr"


async def test_detects_romanian():
    assert await detect_language("Bună dimineața, la ce oră e ședința?", "en") == "ro"


async def test_romanian_written_without_its_own_letters_is_still_romanian():
    assert await detect_language("Buna dimineata, la ce ora e sedinta?", "en") == "ro"


async def test_romanian_and_its_neighbours_are_not_confused():
    assert await detect_language("Buongiorno, a che ora è la riunione?", "ro") == "it"
    assert await detect_language("Buenos días, ¿a qué hora es la reunión?", "ro") == "es"


async def test_detects_arabic():
    assert await detect_language("صباح الخير، متى يبدأ الاجتماع؟", "en") == "ar"


async def test_dutch_and_german_are_not_confused():
    assert await detect_language("Guten Morgen zusammen, wie geht es euch?", "nl") == "de"
    assert await detect_language("Ik kijk er vanavond naar, geen probleem.", "de") == "nl"


async def test_a_near_tie_goes_to_the_senders_own_language():
    assert await detect_language("Добре", "uk") == "uk"
    assert await detect_language("Так", "uk") == "uk"


async def test_a_confident_call_is_never_overridden_by_the_fallback():
    assert await detect_language("Хорошо", "uk") == "ru"
    assert await detect_language("Привіт", "ru") == "uk"
    assert await detect_language("Це важливо для проєкту", "ru") == "uk"
    assert await detect_language("Guten Morgen zusammen", "uk") == "de"


async def test_the_tie_break_only_applies_when_the_sender_is_a_candidate():
    assert await detect_language("Добре", "en") in {"uk", "ru"}


async def test_a_one_word_greeting_is_taken_in_a_language_the_writer_knows():
    """lingua alone ranks "Hello" Italian first, then Spanish, then English."""
    assert await detect_language("Hello", "uk", known=["en", "fr"]) == "en"


async def test_without_that_hint_a_short_text_keeps_linguas_answer():
    assert await detect_language("Hello", "uk") == "it"


async def test_a_confident_short_text_is_not_overruled_by_what_the_writer_knows():
    assert await detect_language("Привіт", "en", known=["en"]) == "uk"


async def test_a_longer_text_is_not_overruled_either():
    assert await detect_language("Buongiorno a tutti, come state?", "uk", known=["en"]) == "it"
