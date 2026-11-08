import pytest

from app.services.translation import cache
from app.services.translation.base import TranslationRequest, TranslationResult

pytestmark = pytest.mark.asyncio


def _req(text: str, **over) -> TranslationRequest:
    return TranslationRequest(
        text=text,
        source_lang="uk",
        target_lang=over.pop("target_lang", "es"),
        context=over.pop("context", []),
        style=over.pop("style", "auto"),
        tier=over.pop("tier", "cheap"),
        sender_gender=over.pop("sender_gender", None),
        recipient_gender=over.pop("recipient_gender", None),
    )


def _result(text: str) -> TranslationResult:
    return TranslationResult(
        text=text, provider="test", model="m", input_tokens=1, output_tokens=1
    )


async def test_a_short_phrase_is_found_again_under_a_conversation_it_never_saw():
    await cache.store(_req("ок", context=["перше повідомлення"]), _result("vale"))

    hit = await cache.lookup(_req("ок", context=["щось геть інше"]))

    assert hit is not None and hit.text == "vale"


async def test_a_long_message_is_not(long_message="а" * (cache._LOOSE_MAX_CHARS + 1)):
    await cache.store(_req(long_message, context=["перше"]), _result("largo"))

    assert await cache.lookup(_req(long_message, context=["інше"])) is None


async def test_the_exact_entry_wins_when_both_exist():
    await cache.store(_req("ок", context=["ранній"]), _result("loose-answer"))
    await cache.store(_req("ок", context=["цей"]), _result("exact-answer"))

    hit = await cache.lookup(_req("ок", context=["ранній"]))

    assert hit is not None and hit.text == "loose-answer"


async def test_a_different_style_is_never_served_from_the_context_free_tier():
    await cache.store(_req("ок", style="auto", context=["a"]), _result("vale"))

    assert await cache.lookup(_req("ок", style="blunt", context=["b"])) is None


async def test_a_different_tier_is_never_served_from_it_either():
    await cache.store(_req("ок", tier="cheap", context=["a"]), _result("vale"))

    assert await cache.lookup(_req("ок", tier="strong", context=["b"])) is None


async def test_the_other_reading_language_still_gets_its_own_translation():
    await cache.store(_req("ок", context=["a"]), _result("vale"))

    other = TranslationRequest(text="ок", source_lang="uk", target_lang="fr", context=["b"])

    assert await cache.lookup(other) is None


async def test_no_entry_outlives_the_week_a_deleted_message_may_linger():
    from app.core.redis import redis_client

    req = _req("ок", context=["a"])
    await cache.store(req, _result("vale"))

    exact = await redis_client.ttl(cache._key(req))
    loose = await redis_client.ttl(cache._loose_key(req))

    assert 0 < exact <= 60 * 60 * 24 * 7, "deleting a message cannot reach this cache"
    assert 0 < loose <= exact, "a context-free answer must never outlive the exact one"


async def test_what_a_man_wrote_is_never_served_to_a_woman_writing_the_same():
    await cache.store(_req("я втомився", sender_gender="male"), _result("je suis fatigué"))

    assert await cache.lookup(_req("я втомився", sender_gender="female")) is None


async def test_nor_from_the_context_free_tier():
    await cache.store(_req("втомився", sender_gender="male", context=["a"]), _result("fatigué"))

    assert await cache.lookup(_req("втомився", sender_gender="female", context=["b"])) is None


async def test_a_woman_writing_and_a_woman_written_to_are_different_questions():
    await cache.store(_req("ти прийшла?", sender_gender="female"), _result("tu es venue ?"))

    assert await cache.lookup(_req("ти прийшла?", recipient_gender="female")) is None


async def test_the_same_person_asking_again_is_still_a_hit():
    await cache.store(_req("я втомилася", sender_gender="female"), _result("je suis fatiguée"))

    hit = await cache.lookup(_req("я втомилася", sender_gender="female"))

    assert hit is not None and hit.text == "je suis fatiguée"


async def test_a_request_with_no_gender_adds_nothing_to_the_key_but_the_prompt_marker():
    req = _req("ок", context=["a"])

    assert cache._shared_parts(req) == ["ок", "uk", "es", "auto", "cheap", cache._PROMPT_RULES]


async def test_an_entry_made_under_the_old_style_wording_is_never_served_again():
    old_key_parts = ["ок", "uk", "es", "business", "cheap"]

    assert cache._shared_parts(_req("ок", style="business")) != old_key_parts


async def test_the_original_style_adds_no_style_marker():
    assert cache._shared_parts(_req("ок", style="auto")) == [
        "ок", "uk", "es", "auto", "cheap", cache._PROMPT_RULES
    ]


async def test_an_arabic_answer_made_before_the_standard_arabic_rule_is_never_served_again():
    old_key_parts = ["ок", "uk", "ar", "auto", "cheap"]

    assert cache._shared_parts(_req("ок", target_lang="ar")) != old_key_parts


async def test_every_other_language_adds_no_target_marker():
    assert cache._shared_parts(_req("ок", target_lang="fr")) == [
        "ок", "uk", "fr", "auto", "cheap", cache._PROMPT_RULES
    ]



async def test_a_gendered_answer_made_before_the_fenced_gender_lines_is_never_served_again():
    old_key_parts = ["ок", "uk", "es", "auto", "cheap", "recipient:female"]

    assert cache._shared_parts(_req("ок", recipient_gender="female")) != old_key_parts
