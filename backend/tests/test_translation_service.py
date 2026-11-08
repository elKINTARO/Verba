import datetime as dt

import pytest_asyncio
from sqlalchemy import select

from app.core.redis import redis_client
from app.models import Chat, ChatMember, Message, MessageTranslation, User
from app.services.translation.base import TranslationResult
from app.services.translation.factory import create_provider
from app.services.translation import cache
from app.services.translation.service import build_request, translate_message, translate_request

MOCK = create_provider("mock")


@pytest_asyncio.fixture(autouse=True)
async def redis_pool():
    redis_client.connection_pool.reset()
    await redis_client.flushdb()
    yield
    redis_client.connection_pool.reset()


class _CountingProvider:

    def __init__(self):
        self.calls = 0
        self.tiers: list[str] = []
        self.contexts: list[list[str]] = []

    async def translate(self, req):
        self.calls += 1
        self.tiers.append(req.tier)
        self.contexts.append(list(req.context))
        return await MOCK.translate(req)


class _FailsForLang:

    def __init__(self, bad_lang):
        self.bad_lang = bad_lang

    async def translate(self, req):
        if req.target_lang == self.bad_lang:
            raise RuntimeError("provider exploded")
        return await MOCK.translate(req)


class _FailsNTimes:

    def __init__(self, n):
        self.n = n
        self.calls = 0

    async def translate(self, req):
        self.calls += 1
        if self.calls <= self.n:
            raise RuntimeError("529 overloaded")
        return await MOCK.translate(req)


async def _user(session, tag, lang):
    user = User(display_name=tag.split("@")[0], reading_language=lang)
    session.add(user)
    await session.flush()
    return user


async def _direct_chat(session, a, b):
    chat = Chat(type="direct", direct_key=":".join(sorted([str(a.id), str(b.id)])))
    session.add(chat)
    await session.flush()
    session.add_all(
        [ChatMember(chat_id=chat.id, user_id=a.id), ChatMember(chat_id=chat.id, user_id=b.id)]
    )
    await session.flush()
    return chat


async def _group_chat(session, members):
    chat = Chat(type="group")
    session.add(chat)
    await session.flush()
    session.add_all([ChatMember(chat_id=chat.id, user_id=m.id) for m in members])
    await session.flush()
    return chat


async def _message(session, chat, sender, text, source_lang, created_at=None):
    msg = Message(
        chat_id=chat.id, sender_id=sender.id, source_lang=source_lang, original_text=text
    )
    if created_at is not None:
        msg.created_at = created_at
    session.add(msg)
    await session.flush()
    return msg


async def _translations(session, message_id):
    rows = await session.execute(
        select(MessageTranslation).where(MessageTranslation.message_id == message_id)
    )
    return rows.scalars().all()


async def test_translates_and_persists_for_a_recipient_in_another_language(session):
    a = await _user(session, "svc_a@x.com", "uk")
    b = await _user(session, "svc_b@x.com", "fr")
    chat = await _direct_chat(session, a, b)
    msg = await _message(session, chat, a, "Привіт", "uk")

    plans = await translate_message(session, msg.id, MOCK)

    assert len(plans) == 1
    plan = plans[0]
    assert plan.target_lang == "fr"
    assert plan.recipient_ids == [b.id]
    assert plan.translated_text == "[fr] Привіт"
    assert plan.frame()["type"] == "message.translated"

    rows = await _translations(session, msg.id)
    assert len(rows) == 1
    assert rows[0].translated_text == "[fr] Привіт"
    assert rows[0].provider == "mock"
    assert rows[0].input_tokens >= 1 and rows[0].output_tokens >= 1


async def test_recipient_reading_source_language_gets_no_translation(session):
    a = await _user(session, "svc_c@x.com", "uk")
    b = await _user(session, "svc_d@x.com", "uk")  # reads the source language
    chat = await _direct_chat(session, a, b)
    msg = await _message(session, chat, a, "Привіт", "uk")

    plans = await translate_message(session, msg.id, MOCK)

    assert plans == []
    assert await _translations(session, msg.id) == []


async def test_redelivery_upserts_instead_of_duplicating(session):
    a = await _user(session, "svc_e@x.com", "uk")
    b = await _user(session, "svc_f@x.com", "de")
    chat = await _direct_chat(session, a, b)
    msg = await _message(session, chat, a, "hi", "uk")

    await translate_message(session, msg.id, MOCK)
    await translate_message(session, msg.id, MOCK)

    rows = await _translations(session, msg.id)
    assert len(rows) == 1


async def test_missing_message_is_a_no_op(session):
    import uuid

    assert await translate_message(session, uuid.uuid4(), MOCK) == []


async def test_identical_text_hits_cache_and_skips_provider(session):
    a = await _user(session, "svc_g@x.com", "uk")
    b = await _user(session, "svc_h@x.com", "es")
    chat = await _direct_chat(session, a, b)
    provider = _CountingProvider()

    m1 = await _message(session, chat, a, "cache me", "uk")
    await translate_message(session, m1.id, provider)
    m2 = await _message(session, chat, a, "cache me", "uk")
    plans = await translate_message(session, m2.id, provider)

    assert provider.calls == 1
    assert plans[0].translated_text == "[es] cache me"
    rows = await _translations(session, m2.id)
    assert rows[0].cached is True
    assert rows[0].input_tokens == 0 and rows[0].output_tokens == 0


async def test_router_tier_reaches_the_provider(session):
    a = await _user(session, "svc_i@x.com", "uk")
    b = await _user(session, "svc_j@x.com", "es")
    chat = await _direct_chat(session, a, b)
    provider = _CountingProvider()

    m = await _message(session, chat, a, "please review the contract deadline", "uk")
    await translate_message(session, m.id, provider)

    assert provider.tiers == ["strong"]


async def test_context_is_recent_originals_oldest_first_and_capped(session):
    a = await _user(session, "svc_k@x.com", "uk")
    b = await _user(session, "svc_l@x.com", "fr")
    chat = await _direct_chat(session, a, b)
    base = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
    for i in range(7):
        await _message(session, chat, a, f"m{i}", "uk", created_at=base + dt.timedelta(minutes=i))
    current = await _message(
        session, chat, a, "current", "uk", created_at=base + dt.timedelta(hours=2)
    )
    provider = _CountingProvider()

    await translate_message(session, current.id, provider)

    assert provider.contexts[0] == [f"Author: m{i}" for i in range(2, 7)]


async def test_context_skips_deleted_and_blank_messages(session):
    a = await _user(session, "svc_p@x.com", "uk")
    b = await _user(session, "svc_q@x.com", "fr")
    chat = await _direct_chat(session, a, b)
    base = dt.datetime(2026, 2, 1, tzinfo=dt.timezone.utc)

    await _message(session, chat, a, "справжній рядок", "uk", created_at=base)
    gone = await _message(
        session, chat, a, "буде видалено", "uk", created_at=base + dt.timedelta(minutes=1)
    )
    gone.original_text = ""
    gone.deleted_at = base + dt.timedelta(minutes=2)
    await _message(session, chat, a, "   ", "uk", created_at=base + dt.timedelta(minutes=3))
    await _message(session, chat, a, "​​", "uk", created_at=base + dt.timedelta(minutes=4))
    await session.flush()

    current = await _message(
        session, chat, a, "поточне", "uk", created_at=base + dt.timedelta(hours=1)
    )
    provider = _CountingProvider()
    await translate_message(session, current.id, provider)

    assert provider.contexts[0] == ["Author: справжній рядок"]


async def test_deleted_message_is_not_translated(session):
    a = await _user(session, "svc_r@x.com", "uk")
    b = await _user(session, "svc_s@x.com", "fr")
    chat = await _direct_chat(session, a, b)
    msg = await _message(session, chat, a, "щось", "uk")
    msg.original_text = ""
    msg.deleted_at = dt.datetime.now(dt.timezone.utc)
    await session.flush()

    provider = _CountingProvider()
    plans = await translate_message(session, msg.id, provider)

    assert plans == []
    assert provider.calls == 0


async def test_one_language_failure_does_not_block_the_others(session):
    a = await _user(session, "svc_m@x.com", "uk")
    b = await _user(session, "svc_n@x.com", "fr")
    c = await _user(session, "svc_o@x.com", "de")
    chat = await _group_chat(session, [a, b, c])
    msg = await _message(session, chat, a, "hello there", "uk")

    plans = await translate_message(session, msg.id, _FailsForLang("fr"))

    by_lang = {p.target_lang: p for p in plans}
    assert by_lang["de"].translated_text
    assert by_lang["fr"].translated_text is None
    rows = await _translations(session, msg.id)
    assert [r.target_lang for r in rows] == ["de"]


async def test_a_dead_provider_still_reaches_the_recipient(session):
    a = await _user(session, "svc_dead_a@x.com", "uk")
    b = await _user(session, "svc_dead_b@x.com", "fr")
    chat = await _direct_chat(session, a, b)
    msg = await _message(session, chat, a, "провайдер лежить", "uk")

    plans = await translate_message(session, msg.id, _FailsForLang("fr"))

    assert len(plans) == 1
    frame = plans[0].frame()
    assert frame["type"] == "message.translation_failed"
    assert plans[0].recipient_ids == [b.id]
    assert "translated_text" not in frame["payload"]


async def test_metrics_see_a_real_translation_and_a_failed_one(session, caplog):
    import logging

    a = await _user(session, "svc_metrics_a@x.com", "uk")
    b = await _user(session, "svc_metrics_b@x.com", "fr")
    c = await _user(session, "svc_metrics_c@x.com", "de")
    chat = await _direct_chat(session, a, b)
    session.add(ChatMember(chat_id=chat.id, user_id=c.id, role="member"))
    await session.flush()
    msg = await _message(session, chat, a, "рахуємо метрики", "uk")

    with caplog.at_level(logging.INFO):
        await translate_message(session, msg.id, _FailsForLang("fr"))

    lines = [r.getMessage() for r in caplog.records if r.name == "verba.translation.metrics"]
    assert any("target=de" in line and "out_tokens=" in line for line in lines)
    assert any("target=fr" in line and "outcome=failed" in line for line in lines)


async def test_a_translation_that_fails_to_persist_is_not_counted_as_delivered(
    session, caplog, monkeypatch
):
    import logging

    from app.services.translation import service

    async def _explode(*args, **kwargs):
        raise RuntimeError("db went away")

    monkeypatch.setattr(service, "_persist", _explode)

    a = await _user(session, "svc_persist_a@x.com", "uk")
    b = await _user(session, "svc_persist_b@x.com", "fr")
    chat = await _direct_chat(session, a, b)
    msg = await _message(session, chat, a, "запис у базу впав", "uk")

    with caplog.at_level(logging.INFO):
        plans = await translate_message(session, msg.id, MOCK)

    assert plans[0].translated_text is None
    lines = [r.getMessage() for r in caplog.records if r.name == "verba.translation.metrics"]
    assert any("outcome=failed" in line for line in lines)
    assert not any("out_tokens=" in line for line in lines)


async def test_a_transient_failure_is_retried_once_then_given_up_on(session, monkeypatch):
    from app.services.translation import service

    monkeypatch.setattr(service, "_RETRY_DELAY_SECONDS", 0)
    a = await _user(session, "svc_retry_a@x.com", "uk")
    b = await _user(session, "svc_retry_b@x.com", "fr")
    chat = await _direct_chat(session, a, b)

    flaky = _FailsNTimes(1)
    msg = await _message(session, chat, a, "перша спроба падає", "uk")
    plans = await translate_message(session, msg.id, flaky)
    assert flaky.calls == 2 and plans[0].translated_text

    always = _FailsNTimes(99)
    msg2 = await _message(session, chat, a, "падає завжди", "uk")
    plans2 = await translate_message(session, msg2.id, always)
    assert always.calls == 2
    assert plans2[0].translated_text is None



class _MetaResponder:
    def __init__(self, meta_calls=99):
        self.meta_calls = meta_calls
        self.calls = 0

    async def translate(self, req):
        self.calls += 1
        if self.calls <= self.meta_calls:
            return TranslationResult(
                text="I'm ready to translate. Please provide the message you'd like me to translate.",
                provider="claude",
                model="m",
                input_tokens=1,
                output_tokens=1,
            )
        return TranslationResult(
            text="Привіт, як справи?", provider="claude", model="m", input_tokens=1, output_tokens=1
        )


async def test_a_non_translation_is_never_cached(session):
    from app.services.translation import cache
    from app.services.translation.base import TranslationRequest

    a = await _user(session, "meta_a@x.com", "en")
    b = await _user(session, "meta_b@x.com", "uk")
    chat = await _direct_chat(session, a, b)
    msg = await _message(session, chat, a, "How are you doing today?", "en")

    plans = await translate_message(session, msg.id, _MetaResponder())

    req = TranslationRequest(text="How are you doing today?", source_lang="en", target_lang="uk")
    assert await cache.lookup(req) is None, "a non-translation must not be cached"
    assert plans[0].translated_text == "How are you doing today?"


async def test_a_wrong_language_answer_is_retried_once(session):
    a = await _user(session, "meta_c@x.com", "en")
    b = await _user(session, "meta_d@x.com", "uk")
    chat = await _direct_chat(session, a, b)
    msg = await _message(session, chat, a, "How are you doing today?", "en")

    provider = _MetaResponder(meta_calls=1)
    plans = await translate_message(session, msg.id, provider)

    assert provider.calls == 2
    assert plans[0].translated_text == "Привіт, як справи?"


async def test_a_real_translation_is_not_rejected(session):
    from app.services.translation.base import TranslationRequest

    class _Good:
        async def translate(self, req):
            return TranslationResult(
                text="Привіт! Ти вже у Львові?",
                provider="claude",
                model="m",
                input_tokens=1,
                output_tokens=1,
            )

    a = await _user(session, "good_a@x.com", "fr")
    b = await _user(session, "good_b@x.com", "uk")
    chat = await _direct_chat(session, a, b)
    msg = await _message(session, chat, a, "Bonjour ! Tu es déjà à Lviv ?", "fr")

    plans = await translate_message(session, msg.id, _Good())

    assert plans[0].translated_text == "Привіт! Ти вже у Львові?"
    from app.services.translation import cache

    req = TranslationRequest(
        text="Bonjour ! Tu es déjà à Lviv ?", source_lang="fr", target_lang="uk"
    )
    assert (await cache.lookup(req)) is not None, "a good translation must still be cached"


class _Answers:
    def __init__(self, text):
        self.text = text
        self.calls = 0

    async def translate(self, req):
        self.calls += 1
        return TranslationResult(
            text=self.text, provider="claude", model="m", input_tokens=1, output_tokens=1
        )


async def test_a_russian_translation_that_sounds_ukrainian_is_still_delivered(session):
    a = await _user(session, "ukru_a@x.com", "uk")
    b = await _user(session, "ukru_b@x.com", "ru")
    chat = await _direct_chat(session, a, b)
    msg = await _message(session, chat, a, "Борщ з пампушками", "uk")
    provider = _Answers("Борщ с пампушками")

    plans = await translate_message(session, msg.id, provider)

    assert plans[0].translated_text == "Борщ с пампушками"
    assert provider.calls == 1


async def test_the_original_handed_back_untouched_is_still_not_a_translation(session):
    a = await _user(session, "ukru_c@x.com", "uk")
    b = await _user(session, "ukru_d@x.com", "ru")
    chat = await _direct_chat(session, a, b)
    msg = await _message(session, chat, a, "Зустрінемося у Львові", "uk")
    provider = _Answers("Зустрінемося у Львові")

    await translate_message(session, msg.id, provider)

    assert provider.calls == 2, "a copy of the source is the wrong language; ask once more"


async def test_english_chatter_is_still_caught_between_cyrillic_languages(session):
    a = await _user(session, "ukru_e@x.com", "uk")
    b = await _user(session, "ukru_f@x.com", "ru")
    chat = await _direct_chat(session, a, b)
    msg = await _message(session, chat, a, "Борщ з пампушками", "uk")
    provider = _Answers("I'm ready to translate. Please provide the message.")

    await translate_message(session, msg.id, provider)

    assert provider.calls == 2


class _FenceEchoer:

    def __init__(self, text="=====TRANSLATE_THIS_28266d4d660e547b=====\nБрате, маю для тебе новину"):
        self.text = text
        self.calls = 0

    async def translate(self, req):
        self.calls += 1
        return TranslationResult(
            text=self.text, provider="claude", model="m", input_tokens=1, output_tokens=1
        )


async def test_a_fence_echo_is_stripped_before_delivery_and_cache(session):
    from app.services.translation import cache
    from app.services.translation.base import TranslationRequest

    a = await _user(session, "fence_a@x.com", "en")
    b = await _user(session, "fence_b@x.com", "uk")
    chat = await _direct_chat(session, a, b)
    msg = await _message(session, chat, a, "Brother, I have news for you", "en")

    plans = await translate_message(session, msg.id, _FenceEchoer())

    assert plans[0].translated_text == "Брате, маю для тебе новину"
    req = TranslationRequest(
        text="Brother, I have news for you", source_lang="en", target_lang="uk"
    )
    cached = await cache.lookup(req)
    assert cached is not None and "TRANSLATE_THIS" not in cached.text


def test_a_fence_lookalike_in_real_text_is_not_stripped():
    from app.services.translation.service import _strip_fence_echo

    legit = "Meet at =====TRANSLATE_THIS_cafe===== on Rynok Square"
    result = TranslationResult(
        text=legit, provider="claude", model="m", input_tokens=1, output_tokens=1
    )
    assert _strip_fence_echo(result).text == legit


async def test_output_that_is_only_fences_falls_back_to_the_original(session):
    from app.services.translation import cache
    from app.services.translation.base import TranslationRequest

    a = await _user(session, "fence_c@x.com", "en")
    b = await _user(session, "fence_d@x.com", "uk")
    chat = await _direct_chat(session, a, b)
    msg = await _message(session, chat, a, "Only fences come back", "en")

    provider = _FenceEchoer(text="=====TRANSLATE_THIS_99bc1dbd560a1308=====")
    plans = await translate_message(session, msg.id, provider)

    assert provider.calls == 2
    assert plans[0].translated_text == "Only fences come back"
    req = TranslationRequest(text="Only fences come back", source_lang="en", target_lang="uk")
    assert await cache.lookup(req) is None


async def _said_twice_in_different_chats(session, phrase: str, tag: str) -> int:
    provider = _CountingProvider()
    base = dt.datetime(2026, 3, 1, tzinfo=dt.timezone.utc)

    for i, lead_in in enumerate(("one two three", "something else entirely")):
        speaker = await _user(session, f"{tag}_a{i}@x.com", "uk")
        reader = await _user(session, f"{tag}_b{i}@x.com", "es")
        chat = await _direct_chat(session, speaker, reader)
        await _message(session, chat, speaker, lead_in, "uk", created_at=base)
        message = await _message(
            session, chat, speaker, phrase, "uk", created_at=base + dt.timedelta(minutes=1)
        )
        await translate_message(session, message.id, provider)

    return provider.calls


async def test_a_long_message_in_a_different_context_is_translated_again(session):
    calls = await _said_twice_in_different_chats(
        session, "Yes, let us go ahead with that and settle the rest tomorrow", "ctxlong"
    )

    assert calls == 2


async def test_a_short_phrase_is_translated_once_however_the_chat_around_it_differs(session):
    calls = await _said_twice_in_different_chats(session, "ok deal", "ctxshort")

    assert calls == 1


async def test_a_meta_reply_in_english_is_delivered_but_not_cached(session):
    from app.services.translation import cache
    from app.services.translation.base import TranslationRequest

    class _EnglishMeta:
        async def translate(self, req):
            return TranslationResult(
                text="I'm sorry, I can't assist with that. Please provide the message.",
                provider="claude",
                model="m",
                input_tokens=1,
                output_tokens=1,
            )

    a = await _user(session, "enmeta_a@x.com", "uk")
    b = await _user(session, "enmeta_b@x.com", "en")
    chat = await _direct_chat(session, a, b)
    msg = await _message(session, chat, a, "Привіт, як справи?", "uk")

    plans = await translate_message(session, msg.id, _EnglishMeta())

    assert plans[0].translated_text.startswith("I'm sorry")
    req = TranslationRequest(text="Привіт, як справи?", source_lang="uk", target_lang="en")
    assert await cache.lookup(req) is None


async def test_a_real_english_translation_is_still_cached(session):
    from app.services.translation import cache
    from app.services.translation.base import TranslationRequest

    class _GoodEnglish:
        async def translate(self, req):
            return TranslationResult(
                text="Hi, how are you?",
                provider="claude",
                model="m",
                input_tokens=1,
                output_tokens=1,
            )

    a = await _user(session, "engood_a@x.com", "uk")
    b = await _user(session, "engood_b@x.com", "en")
    chat = await _direct_chat(session, a, b)
    msg = await _message(session, chat, a, "Привіт, як справи?", "uk")

    plans = await translate_message(session, msg.id, _GoodEnglish())

    assert plans[0].translated_text == "Hi, how are you?"
    req = TranslationRequest(text="Привіт, як справи?", source_lang="uk", target_lang="en")
    assert (await cache.lookup(req)) is not None


async def test_the_cache_does_not_serve_one_tier_s_answer_to_another(session):
    from app.services.translation import cache
    from app.services.translation.base import TranslationRequest

    base = dict(
        text="Дедлайн горить.",
        source_lang="uk",
        target_lang="en",
        style="auto",
        context=["Привіт"],
    )
    cheap = TranslationRequest(**base, tier="cheap")
    strong = TranslationRequest(**base, tier="strong")

    assert cache._key(cheap) != cache._key(strong)

    await cache.store(cheap, TranslationResult(
        text="the deadline is burning",
        provider="claude",
        model="claude-haiku-4-5",
        input_tokens=1,
        output_tokens=1,
    ))
    assert (await cache.lookup(cheap)).text == "the deadline is burning"
    assert await cache.lookup(strong) is None


class _SlowProvider:

    def __init__(self, delay=0.1):
        self.delay = delay
        self.open = 0
        self.peak = 0

    async def translate(self, req):
        import asyncio

        self.open += 1
        self.peak = max(self.peak, self.open)
        try:
            await asyncio.sleep(self.delay)
            return await MOCK.translate(req)
        finally:
            self.open -= 1


class TestLanguagesGoOutTogether:
    async def test_four_languages_are_translated_at_once(self, session):
        sender = await _user(session, "gather-sender@x.com", "uk")
        readers = [await _user(session, f"r-{lang}@x.com", lang) for lang in ("fr", "de", "es", "it")]
        chat = await _group_chat(session, [sender, *readers])
        msg = await _message(session, chat, sender, "Договір підписано", "uk")
        provider = _SlowProvider()

        await translate_message(session, msg.id, provider)

        assert provider.peak == 4

    async def test_the_wall_clock_is_one_call_not_four(self, session):
        import time

        sender = await _user(session, "gather-s2@x.com", "uk")
        readers = [await _user(session, f"r2-{lang}@x.com", lang) for lang in ("fr", "de", "es", "it")]
        chat = await _group_chat(session, [sender, *readers])
        msg = await _message(session, chat, sender, "Зустріч о десятій", "uk")
        provider = _SlowProvider(delay=0.2)

        started = time.monotonic()
        await translate_message(session, msg.id, provider)
        elapsed = time.monotonic() - started

        assert elapsed < 0.5

    async def test_every_language_still_gets_stored(self, session):
        sender = await _user(session, "gather-s3@x.com", "uk")
        readers = [await _user(session, f"r3-{lang}@x.com", lang) for lang in ("fr", "de", "es")]
        chat = await _group_chat(session, [sender, *readers])
        msg = await _message(session, chat, sender, "Дякую", "uk")

        plans = await translate_message(session, msg.id, _SlowProvider(delay=0))

        stored = {t.target_lang for t in await _translations(session, msg.id)}
        assert stored == {"fr", "de", "es"}
        assert {p.target_lang for p in plans} == {"fr", "de", "es"}

    async def test_one_language_failing_does_not_cost_the_others_theirs(self, session):
        sender = await _user(session, "gather-s4@x.com", "uk")
        readers = [await _user(session, f"r4-{lang}@x.com", lang) for lang in ("fr", "de", "es")]
        chat = await _group_chat(session, [sender, *readers])
        msg = await _message(session, chat, sender, "Рахунок оплачено", "uk")

        plans = await translate_message(session, msg.id, _FailsForLang("de"))

        by_lang = {p.target_lang: p.translated_text for p in plans}
        assert by_lang["de"] is None
        assert by_lang["fr"] is not None and by_lang["es"] is not None

    async def test_the_recipients_of_each_language_still_line_up(self, session):
        sender = await _user(session, "gather-s5@x.com", "uk")
        fr = await _user(session, "r5-fr@x.com", "fr")
        de = await _user(session, "r5-de@x.com", "de")
        chat = await _group_chat(session, [sender, fr, de])
        msg = await _message(session, chat, sender, "Все готово", "uk")

        plans = await translate_message(session, msg.id, _SlowProvider(delay=0))

        assert {p.target_lang: p.recipient_ids for p in plans} == {
            "fr": [fr.id],
            "de": [de.id],
        }

    async def test_calls_in_flight_are_bounded(self, session, monkeypatch):
        import asyncio

        from app.services.translation import service as service_module

        monkeypatch.setattr(service_module, "_in_flight", asyncio.Semaphore(2))
        sender = await _user(session, "gather-s6@x.com", "uk")
        readers = [await _user(session, f"r6-{lang}@x.com", lang) for lang in ("fr", "de", "es", "it")]
        chat = await _group_chat(session, [sender, *readers])
        msg = await _message(session, chat, sender, "Домовились", "uk")
        provider = _SlowProvider()

        await translate_message(session, msg.id, provider)

        assert provider.peak == 2


async def test_a_message_that_is_only_a_file_is_not_sent_to_the_provider(session):
    a = await _user(session, "photo_a@x.com", "uk")
    b = await _user(session, "photo_b@x.com", "fr")
    chat = await _direct_chat(session, a, b)
    msg = await _message(session, chat, a, "", "uk")
    provider = _CountingProvider()

    plans = await translate_message(session, msg.id, provider)

    assert plans == []
    assert provider.calls == 0
    assert await _translations(session, msg.id) == []


async def test_a_caption_takes_the_ordinary_path(session):
    a = await _user(session, "cap_a@x.com", "uk")
    b = await _user(session, "cap_b@x.com", "fr")
    chat = await _direct_chat(session, a, b)
    msg = await _message(session, chat, a, "ось звіт", "uk")
    provider = _CountingProvider()

    plans = await translate_message(session, msg.id, provider)

    assert provider.calls == 1
    assert plans[0].translated_text == "[fr] ось звіт"


class TestTranslationSwitchedOff:
    async def _member(self, session, chat, user):
        return await session.scalar(
            select(ChatMember).where(ChatMember.chat_id == chat.id, ChatMember.user_id == user.id)
        )

    async def test_a_reader_who_switched_it_off_everywhere_costs_nothing(self, session):
        a = await _user(session, "off_a@x.com", "uk")
        b = await _user(session, "off_b@x.com", "fr")
        b.realtime_translation_enabled = False
        chat = await _direct_chat(session, a, b)
        msg = await _message(session, chat, a, "Привіт, як справи?", "uk")
        provider = _CountingProvider()

        plans = await translate_message(session, msg.id, provider)

        assert provider.calls == 0
        assert plans == []

    async def test_switching_it_off_in_one_chat_is_enough(self, session):
        a = await _user(session, "off_c@x.com", "uk")
        b = await _user(session, "off_d@x.com", "fr")
        chat = await _direct_chat(session, a, b)
        (await self._member(session, chat, b)).realtime_translation_enabled = False
        msg = await _message(session, chat, a, "Привіт, як справи?", "uk")
        provider = _CountingProvider()

        await translate_message(session, msg.id, provider)

        assert provider.calls == 0

    async def test_the_others_in_a_group_still_get_theirs(self, session):
        a = await _user(session, "off_e@x.com", "uk")
        off = await _user(session, "off_f@x.com", "fr")
        on = await _user(session, "off_g@x.com", "de")
        off.realtime_translation_enabled = False
        chat = await _group_chat(session, [a, off, on])
        msg = await _message(session, chat, a, "Привіт усім", "uk")
        provider = _CountingProvider()

        plans = await translate_message(session, msg.id, provider)

        assert provider.calls == 1
        assert [(p.target_lang, p.recipient_ids) for p in plans] == [("de", [on.id])]

    async def test_a_reader_sharing_a_language_with_someone_who_wants_it_is_left_out(self, session):
        a = await _user(session, "off_h@x.com", "uk")
        off = await _user(session, "off_i@x.com", "fr")
        on = await _user(session, "off_j@x.com", "fr")
        off.realtime_translation_enabled = False
        chat = await _group_chat(session, [a, off, on])
        msg = await _message(session, chat, a, "Привіт усім", "uk")

        plans = await translate_message(session, msg.id, _CountingProvider())

        assert [p.recipient_ids for p in plans] == [[on.id]]

    async def test_pressing_translate_still_translates_for_whoever_pressed_it(self, session):
        a = await _user(session, "off_k@x.com", "uk")
        b = await _user(session, "off_l@x.com", "fr")
        b.realtime_translation_enabled = False
        chat = await _direct_chat(session, a, b)
        msg = await _message(session, chat, a, "Привіт, як справи?", "uk")
        provider = _CountingProvider()

        plans = await translate_message(session, msg.id, provider, frozenset({b.id}))

        assert provider.calls == 1
        assert plans[0].recipient_ids == [b.id]
        assert plans[0].translated_text


class _RecordingProvider:

    def __init__(self):
        self.requests = []

    async def translate(self, req):
        self.requests.append(req)
        return await MOCK.translate(req)


async def test_a_direct_chat_tells_the_model_both_genders(session):
    olena = await _user(session, "g_olena@x.com", "uk")
    olena.gender = "female"
    pierre = await _user(session, "g_pierre@x.com", "fr")
    pierre.gender = "male"
    chat = await _direct_chat(session, olena, pierre)
    msg = await _message(session, chat, olena, "Я втомилася, а ти?", "uk")
    provider = _RecordingProvider()

    await translate_message(session, msg.id, provider)

    [req] = provider.requests
    assert (req.sender_gender, req.recipient_gender) == ("female", "male")


async def test_a_group_names_nobody_as_the_one_addressed(session):
    author = await _user(session, "g_author@x.com", "uk")
    author.gender = "male"
    first = await _user(session, "g_first@x.com", "fr")
    first.gender = "female"
    second = await _user(session, "g_second@x.com", "fr")
    second.gender = "female"
    chat = await _group_chat(session, [author, first, second])
    msg = await _message(session, chat, author, "Ви прийшли?", "uk")
    provider = _RecordingProvider()

    await translate_message(session, msg.id, provider)

    [req] = provider.requests
    assert (req.sender_gender, req.recipient_gender) == ("male", None)


async def test_declining_to_say_tells_the_model_nothing(session):
    author = await _user(session, "g_declined@x.com", "uk")
    author.gender = "unspecified"
    reader = await _user(session, "g_reader@x.com", "fr")
    chat = await _direct_chat(session, author, reader)
    msg = await _message(session, chat, author, "Я втомився", "uk")
    provider = _RecordingProvider()

    await translate_message(session, msg.id, provider)

    [req] = provider.requests
    assert (req.sender_gender, req.recipient_gender) == (None, None)


async def test_the_chat_and_the_testers_build_the_same_request(session):
    olena = await _user(session, "same_olena@x.com", "uk")
    olena.gender = "female"
    pierre = await _user(session, "same_pierre@x.com", "fr")
    pierre.gender = "unspecified"
    chat = await _direct_chat(session, olena, pierre)
    start = dt.datetime(2026, 9, 1, tzinfo=dt.timezone.utc)
    await _message(session, chat, olena, "Привіт", "uk", created_at=start)
    await _message(session, chat, pierre, "Salut", "fr", created_at=start + dt.timedelta(minutes=1))
    msg = await _message(
        session, chat, olena, "Надішли рахунок", "uk", created_at=start + dt.timedelta(minutes=2)
    )
    msg.style = "business"
    provider = _RecordingProvider()

    await translate_message(session, msg.id, provider)

    [sent] = provider.requests
    assert sent == build_request(
        text="Надішли рахунок",
        source_lang="uk",
        target_lang="fr",
        style="business",
        context=["Author: Привіт", "Other person: Salut"],
        sender_gender="female",
        recipient_gender="unspecified",
    )


async def test_a_run_without_the_cache_never_reads_or_writes_it():
    req = build_request(
        text="ок",
        source_lang="uk",
        target_lang="fr",
        style="auto",
        context=[],
        sender_gender=None,
        recipient_gender=None,
    )
    stale = TranslationResult(text="stale", provider="t", model="m", input_tokens=1, output_tokens=1)
    await cache.store(req, stale)
    provider = _CountingProvider()

    result = await translate_request(provider, req, use_cache=False)

    assert provider.calls == 1 and result.text != "stale"
    hit = await cache.lookup(req)
    assert hit is not None and hit.text == "stale"


def test_an_english_note_after_the_translation_is_cut():
    from app.services.translation.service import _without_afterthought

    leaked = (
        "Привіт! Хочу попередити тебе щодо звіту.\n\n"
        "Wait, I must correct the gendered form: the source gives no gender cues.\n\n"
        "Привіт! Хочу попередити тебе щодо звіту, цифр ще немає."
    )

    assert _without_afterthought(leaked, "Salut ! Je voulais te prévenir.") == (
        "Привіт! Хочу попередити тебе щодо звіту."
    )


def test_a_second_version_without_any_note_is_cut():
    from app.services.translation.service import _without_afterthought

    leaked = (
        "Домовились 😂 Але хамсу смажу я, а ти займаєшся вугіллям і димом.\n\n"
        "Домовились 😂 Але хамура смажу я, а ти займаєшся вугіллям і димом."
    )

    assert _without_afterthought(leaked, "اتفقنا يا شيخ") == leaked.split("\n\n")[0]


def test_a_correction_in_the_target_language_is_cut_even_when_nothing_repeats():
    from app.services.translation.service import _without_afterthought

    leaked = "Поки не купила... 💡\n\nСтоп, виправляю: поки не купив."

    assert _without_afterthought(leaked, "قبل ما تشتري") == "Поки не купила... 💡"


def test_paragraphs_the_source_already_had_are_never_cut():
    from app.services.translation.service import _without_afterthought

    source = "Супер!\n\nА зі страховкою: ні."
    translated = "Super!\n\nEt pour l'assurance : non."

    assert _without_afterthought(translated, source) == translated


async def test_a_translation_with_an_afterthought_is_retried_and_then_delivered_trimmed(session):
    class _Rambler:
        calls = 0

        async def translate(self, req):
            self.calls += 1
            return TranslationResult(
                text="Привіт, як справи?\n\nWait, correction: Привіт, як ся маєш?",
                provider="claude",
                model="m",
                input_tokens=1,
                output_tokens=1,
            )

    a = await _user(session, "rambler_a@x.com", "en")
    b = await _user(session, "rambler_b@x.com", "uk")
    chat = await _direct_chat(session, a, b)
    msg = await _message(session, chat, a, "Hi, how are you?", "en")
    rambler = _Rambler()

    plans = await translate_message(session, msg.id, rambler)

    assert rambler.calls == 2
    assert plans[0].translated_text == "Привіт, як справи?"


def test_double_encoded_spanish_is_recognised():
    from app.services.translation.service import _is_mojibake

    assert _is_mojibake("ÂĄHola! QuĂ© bueno que trabajes en extranjerĂa, ÂżcuĂĄnto cuesta?")


def test_real_romanian_polish_and_turkish_are_not_mojibake():
    from app.services.translation.service import _is_mojibake

    for text in (
        "Ăsta e un mesaj în română: Âmbii au venit să ia ceaiul la ora cinci.",
        "Ąkurat tak, żółć i źdźbło — wszystko się zgadza, dziękuję.",
        "Çok teşekkürler, İyi akşamlar ve Ğ harfi ile Şeker.",
        "¡Hola! ¿Qué tal? Todo está en orden.",
    ):
        assert not _is_mojibake(text)


def test_a_russian_correction_after_the_translation_is_cut():
    from app.services.translation.service import _without_afterthought

    source = "Haklısın.\n\nBu yüzden işverenine sor."
    leaked = (
        "Вы правы.\n\nПоэтому спросите работодателя.\n\n"
        "Подождите: в тексте выше я невольно употребил женскую форму. Исправляю: «исходил»."
    )

    assert _without_afterthought(leaked, source) == "Вы правы.\n\nПоэтому спросите работодателя."


def test_a_correction_marker_in_other_target_languages_is_cut():
    from app.services.translation.service import _without_afterthought

    for lang_note in ("Attends, je corrige : ...", "Warte, Korrektur: ...", "Czekaj, poprawka: ..."):
        assert _without_afterthought(f"Texte.\n\n{lang_note}", "Source.") == "Texte."


def test_a_paragraph_that_only_starts_like_a_marker_is_kept():
    from app.services.translation.service import _without_afterthought

    translated = "Texte.\n\nMomentan ist das Büro geschlossen, notre équipe revient lundi."

    assert _without_afterthought(translated, "Source.") == translated


def test_the_authors_earlier_line_carries_the_translation_its_reader_was_shown():
    from app.services.translation.service import context_line

    assert context_line(mine=False, original="Tak?") == "Other person: Tak?"
    assert context_line(mine=True, original="Dobrze") == "Author: Dobrze"
    assert context_line(mine=True, original="Dobrze", as_read="Гаразд") == (
        "Author: Dobrze\nAuthor, as the reader was shown it: Гаразд"
    )


async def test_the_context_shows_each_reader_the_translation_in_his_own_language(session):
    from app.models.message_translation import MessageTranslation

    a = await _user(session, "ctx_a@x.com", "pl")
    b = await _user(session, "ctx_b@x.com", "uk")
    chat = await _direct_chat(session, a, b)
    base = dt.datetime(2026, 3, 1, tzinfo=dt.timezone.utc)
    earlier = await _message(session, chat, a, "Dobrze", "pl", created_at=base)
    await _message(
        session, chat, b, "Чи зручно вам?", "uk", created_at=base + dt.timedelta(minutes=1)
    )
    for lang, text in (("uk", "Гаразд"), ("fr", "D'accord")):
        session.add(
            MessageTranslation(
                message_id=earlier.id,
                target_lang=lang,
                translated_text=text,
                provider="claude",
                model="m",
            )
        )
    current = await _message(
        session, chat, a, "Super", "pl", created_at=base + dt.timedelta(hours=1)
    )
    await session.flush()
    provider = _CountingProvider()

    await translate_message(session, current.id, provider)

    assert provider.contexts[0] == [
        "Author: Dobrze\nAuthor, as the reader was shown it: Гаразд",
        "Other person: Чи зручно вам?",
    ]


def _uk_request(source="Filosofisch én hongerig."):
    return build_request(
        text=source,
        source_lang="nl",
        target_lang="uk",
        style="auto",
        context=[],
        sender_gender=None,
        recipient_gender=None,
    )


def test_a_latin_letter_inside_a_cyrillic_word_is_caught():
    from app.services.translation.service import _mixes_scripts

    for text in (
        "тарілка smażеної риби",
        "Мирoцкое озеро",
        "Мемorandumului",
        "Domовились",
        "дpositивний",
        "зберeш",
        "гороховe",
    ):
        assert _mixes_scripts(text, _uk_request())


def test_whole_latin_words_and_plain_cyrillic_are_not_mixed_script():
    from app.services.translation.service import _mixes_scripts

    for text in ("Купив iPhone і Wi-Fi роутер", "Зустрінемось у Zoom о п'ятій", "Звичайний текст"):
        assert not _mixes_scripts(text, _uk_request())


def test_a_source_that_mixes_alphabets_itself_is_left_alone():
    from app.services.translation.service import _mixes_scripts

    assert not _mixes_scripts("привiт друже", _uk_request(source="привiт друже"))


def test_other_target_languages_are_never_checked_for_mixed_script():
    from app.services.translation.service import _mixes_scripts

    pl = build_request(
        text="Привіт",
        source_lang="uk",
        target_lang="pl",
        style="auto",
        context=[],
        sender_gender=None,
        recipient_gender=None,
    )
    assert not _mixes_scripts("cześć Привіт", pl)


def test_a_correction_inside_one_line_keeps_only_what_follows_the_marker():
    from app.services.translation.service import _without_afterthought

    leaked = "Так, дякую largely — ні, переклад: Так, дуже дякую, тоді чекаю на лист і поки пакую XL."

    assert _without_afterthought(leaked, "ja top dankjewel") == (
        "Так, дуже дякую, тоді чекаю на лист і поки пакую XL."
    )


def test_a_source_that_says_no_translation_colon_is_not_cut():
    from app.services.translation.service import _without_afterthought

    source = "Nee, vertaling: dat is het woord."
    translated = "Ні, переклад: це слово."

    assert _without_afterthought(translated, source) == translated


async def test_a_word_with_mixed_alphabets_twice_is_delivered_not_replaced_by_the_original(session):
    class _Mixer:
        calls = 0

        async def translate(self, req):
            self.calls += 1
            return TranslationResult(
                text="Привіт, сьогодні в мене тарілка smażеної риби на обід, а ввечері прогулянка.",
                provider="claude",
                model="m",
                input_tokens=1,
                output_tokens=1,
            )

    a = await _user(session, "mixer_a@x.com", "nl")
    b = await _user(session, "mixer_b@x.com", "uk")
    chat = await _direct_chat(session, a, b)
    msg = await _message(
        session, chat, a, "Hallo, vandaag eet ik gebakken vis en ga ik later wandelen.", "nl"
    )
    mixer = _Mixer()

    plans = await translate_message(session, msg.id, mixer)

    assert mixer.calls == 2
    assert "smażеної" in plans[0].translated_text
    assert plans[0].translated_text != msg.original_text
