from types import SimpleNamespace

from app.services.translation import cache, service
from app.services.translation.base import TranslationResult
from app.services.translation.factory import create_provider
from qa.conversation import MAX_LINES, MIN_LINES_BEFORE_END, run_conversation
from qa.scenarios import Persona, Setup

MOCK = create_provider("mock")

SETUP = Setup(
    scenario="rent",
    brief="A tenant and a landlord settle the move-out date and the deposit.",
    a=Persona(lang="uk", manner="Slang", style="blunt", gender="female", goal="deposit back"),
    b=Persona(lang="fr", manner="Literary", style="business", gender="male", goal="keep some"),
    starts="a",
)


def _uk(i):
    return f"Ми зустрінемося завтра о {i} годині біля вокзалу, добре?"


def _fr(i):
    return f"Nous nous retrouvons demain à {i} heures devant la gare, d'accord ?"


def _alternating(n, suffix=""):
    return [(_uk(i) if i % 2 == 0 else _fr(i)) + suffix for i in range(n)]


class _Bots:
    def __init__(self, replies):
        self.replies = list(replies)
        self.requests = []
        self.messages = self

    async def create(self, **request):
        self.requests.append(request)
        reply = self.replies.pop(0) if self.replies else _uk(99)
        if isinstance(reply, Exception):
            raise reply
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text=reply)],
            usage=SimpleNamespace(input_tokens=10, output_tokens=5),
        )


class _Recording:
    def __init__(self, answer=None):
        self.requests = []
        self.answer = answer

    async def translate(self, req):
        self.requests.append(req)
        if self.answer is not None:
            return self.answer(req)
        return await MOCK.translate(req)


async def _run(replies, provider=None):
    provider = provider or _Recording()
    bots = _Bots(replies)
    conversation = await run_conversation(SETUP, bots, "bot-model", provider)
    return conversation, bots, provider


def _unlabelled(line: str) -> str:
    return line.split(": ", 1)[1].split("\n")[0]


async def test_each_line_is_translated_with_the_last_five_originals_as_context():
    replies = _alternating(7)
    replies[6] += "\n<END>"
    replies.append("<END>")

    conversation, _, provider = await _run(replies)

    assert [_unlabelled(line) for line in provider.requests[6].context] == replies[1:6]
    assert provider.requests[0].context == []
    assert [line.original for line in conversation.lines][:6] == replies[:6]


async def test_the_sender_style_and_both_genders_reach_the_translation():
    conversation, _, provider = await _run(_alternating(2) + ["<END>"])

    first, second = provider.requests[:2]
    assert (first.source_lang, first.target_lang, first.style) == ("uk", "fr", "blunt")
    assert (first.sender_gender, first.recipient_gender) == ("female", "male")
    assert (second.source_lang, second.target_lang, second.style) == ("fr", "uk", "business")
    assert (second.sender_gender, second.recipient_gender) == ("male", "female")


async def test_the_other_bot_reads_the_translation_and_its_own_lines_in_the_original():
    replies = _alternating(3)

    _, bots, _ = await _run(replies + ["<END>"])

    seen_by_b = bots.requests[1]["messages"]
    assert seen_by_b[-1] == {"role": "user", "content": f"[fr] {replies[0]}"}
    seen_by_a = bots.requests[2]["messages"]
    assert seen_by_a[-2:] == [
        {"role": "assistant", "content": replies[0]},
        {"role": "user", "content": f"[uk] {replies[1]}"},
    ]


async def test_end_before_the_eighth_line_is_ignored():
    conversation, _, _ = await _run(_alternating(MAX_LINES, suffix="\n<END>"))

    assert len(conversation.lines) == MIN_LINES_BEFORE_END
    assert conversation.ended_by == "end" and conversation.finished


async def test_twenty_lines_is_the_hard_stop():
    conversation, bots, _ = await _run(_alternating(MAX_LINES + 5))

    assert len(conversation.lines) == MAX_LINES and len(bots.requests) == MAX_LINES
    assert conversation.ended_by == "cap" and conversation.finished


async def test_a_bare_end_closes_the_conversation_whenever_it_comes():
    conversation, _, _ = await _run(_alternating(3) + ["<END>"])

    assert len(conversation.lines) == 3 and conversation.ended_by == "end"


async def test_a_bot_that_fails_twice_leaves_the_conversation_unfinished():
    conversation, _, _ = await _run(_alternating(2) + [RuntimeError("529"), RuntimeError("529")])

    assert len(conversation.lines) == 2
    assert conversation.ended_by == "bot_error" and not conversation.finished


async def test_a_failed_translation_is_a_finding_not_a_crash(monkeypatch):
    monkeypatch.setattr(service, "_RETRY_DELAY_SECONDS", 0)

    def explode(req):
        raise RuntimeError("provider down")

    conversation, bots, _ = await _run(_alternating(2) + ["<END>"], _Recording(explode))

    first = conversation.lines[0]
    assert first.translation is None and first.translation_error == "RuntimeError"
    assert bots.requests[1]["messages"][-1]["content"] == first.original


async def test_a_line_delivered_in_the_original_is_marked_untranslated(monkeypatch):
    monkeypatch.setattr(service, "_RETRY_DELAY_SECONDS", 0)

    def echo(req):
        return TranslationResult(
            text=req.text, provider="stub", model="m", input_tokens=1, output_tokens=1
        )

    conversation, _, _ = await _run(_alternating(1) + ["<END>"], _Recording(echo))

    [line] = conversation.lines
    assert line.untranslated and line.translation == line.original


async def test_a_line_in_the_readers_own_language_is_not_translated():
    conversation, bots, provider = await _run([_fr(1), "<END>"])

    [line] = conversation.lines
    assert line.same_language and line.translation is None and line.source_lang == "fr"
    assert provider.requests == []
    assert bots.requests[1]["messages"][-1]["content"] == _fr(1)


async def test_the_translation_never_touches_the_cache(monkeypatch):
    async def forbidden(*args):
        raise AssertionError("the cache was used")

    monkeypatch.setattr(cache, "lookup", forbidden)
    monkeypatch.setattr(cache, "store", forbidden)

    conversation, _, _ = await _run(_alternating(1) + ["<END>"])

    [line] = conversation.lines
    assert line.translation_error is None and line.translation is not None


async def test_the_record_survives_a_trip_through_json():
    conversation, _, _ = await _run(_alternating(2) + ["<END>"])

    again = type(conversation).model_validate_json(conversation.model_dump_json())

    assert again == conversation


async def test_a_line_with_no_words_counts_as_the_senders_language_as_in_the_app():
    conversation, _, provider = await _run(["👍👍🔥", "<END>"])

    [line] = conversation.lines
    assert line.source_lang == "uk" and not line.same_language
    assert len(provider.requests) == 1


async def test_an_answer_that_rightly_equals_the_original_is_not_untranslated():
    def same(req):
        return TranslationResult(
            text=req.text, provider="stub", model="m", input_tokens=1, output_tokens=1
        )

    conversation, _, _ = await _run(["👍👍🔥", "<END>"], _Recording(same))

    [line] = conversation.lines
    assert line.translation == "👍👍🔥" and not line.untranslated


async def test_a_bot_that_answers_nothing_twice_is_unfinished_not_ended():
    conversation, _, _ = await _run(_alternating(2) + ["", ""])

    assert len(conversation.lines) == 2 and conversation.ended_by == "bot_error"


async def test_an_unfinished_conversation_keeps_the_reason_the_api_gave():
    refusal = RuntimeError('"thinking.type.disabled" is not supported for this model')

    conversation, _, _ = await _run([refusal, refusal])

    assert conversation.ended_by == "bot_error"
    assert "RuntimeError" in conversation.error and "thinking.type.disabled" in conversation.error


async def test_an_unfinished_conversation_keeps_what_the_failed_bot_turns_cost():
    conversation, _, _ = await _run(_alternating(2) + ["", ""])

    assert conversation.ended_by == "bot_error"
    assert (conversation.failed_bot_input_tokens, conversation.failed_bot_output_tokens) == (20, 10)


def test_a_line_by_the_author_carries_what_the_reader_was_shown_and_the_others_do_not():
    from qa.conversation import Line, context_for

    lines = [
        Line(side="a", original="Dobrze", source_lang="pl", target_lang="uk", translation="Гаразд"),
        Line(side="b", original="Чи зручно?", source_lang="uk", target_lang="pl", translation="Czy wygodnie?"),
    ]

    assert context_for(lines, "a") == [
        "Author: Dobrze\nAuthor, as the reader was shown it: Гаразд",
        "Other person: Чи зручно?",
    ]
