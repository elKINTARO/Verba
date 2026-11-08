from app.services.documents import TextUnit
from app.services.translation import documents as document_translation
from app.services.translation import metrics
from app.services.translation.base import TranslationResult
from app.services.translation.documents import batches, translate_units
from app.services.translation.prompts import number_units, read_numbered


def units(*texts: str) -> list[TextUnit]:
    return [TextUnit(id=f"p:{index}", text=text) for index, text in enumerate(texts)]


def _result(text: str, input_tokens: int = 10, output_tokens: int = 20) -> TranslationResult:
    return TranslationResult(
        text=text,
        provider="fake",
        model="fake-model",
        input_tokens=input_tokens,
        output_tokens=output_tokens,
    )


class _Upper:
    def __init__(self):
        self.calls: list[int] = []
        self.contexts: list[list[str]] = []
        self.kinds: list[str] = []
        self.tiers: list[str] = []

    def _answer(self, req) -> list[str]:
        return [line.upper() for line in read_numbered(req.text)]

    async def translate(self, req):
        lines = self._answer(req)
        self.calls.append(len(read_numbered(req.text)))
        self.contexts.append(list(req.context))
        self.kinds.append(req.kind)
        self.tiers.append(req.tier)
        return _result(number_units(lines))


class _DropsOneLine(_Upper):

    async def translate(self, req):
        lines = self._answer(req)
        self.calls.append(len(lines))
        self.contexts.append(list(req.context))
        self.kinds.append(req.kind)
        self.tiers.append(req.tier)
        return _result(number_units(lines if len(lines) == 1 else lines[:-1]))


class _Explodes:
    def __init__(self):
        self.calls = 0

    async def translate(self, req):
        self.calls += 1
        raise RuntimeError("provider is down")


class _ExplodesAfter(_Upper):
    def __init__(self, calls_before_failure: int):
        super().__init__()
        self.budget = calls_before_failure

    async def translate(self, req):
        if self.budget <= 0:
            raise RuntimeError("provider is down")
        self.budget -= 1
        return await super().translate(req)


class _DropsThenExplodes(_DropsOneLine):
    def __init__(self, calls_before_failure: int):
        super().__init__()
        self.budget = calls_before_failure
        self.attempts = 0

    async def translate(self, req):
        self.attempts += 1
        if self.budget <= 0:
            raise RuntimeError("provider is down")
        self.budget -= 1
        return await super().translate(req)


def test_short_paragraphs_share_one_call():
    assert len(list(batches(units("Перший", "Другий", "Третій")))) == 1


def test_a_batch_stops_before_it_grows_past_the_ceiling():
    grouped = list(batches(units(*["я" * 3000] * 3)))

    assert [len(batch) for batch in grouped] == [1, 1, 1]


def test_a_paragraph_is_never_split_between_two_calls():
    grouped = list(batches(units("я" * 4000, "б" * 4000)))

    assert [unit.text for batch in grouped for unit in batch] == ["я" * 4000, "б" * 4000]


def test_a_paragraph_too_long_for_any_call_is_left_out():
    grouped = list(batches(units("я" * 6000, "Короткий")))

    assert [unit.text for batch in grouped for unit in batch] == ["Короткий"]


def test_no_paragraphs_means_no_calls():
    assert list(batches([])) == []


def test_a_batch_of_short_labels_stops_counting_by_characters_alone():
    grouped = list(batches(units(*["Ціна"] * 1000)))

    assert max(len(batch) for batch in grouped) <= 400


def test_a_sheet_of_short_labels_does_not_become_one_enormous_call():
    labels = units(*["USD"] * 1666)

    envelopes = [number_units([unit.text for unit in batch]) for batch in batches(labels)]

    assert max(len(envelope) for envelope in envelopes) < 8_750


def test_every_short_label_is_still_in_some_batch():
    labels = units(*[f"Код{n}" for n in range(1000)])

    grouped = [unit.text for batch in batches(labels) for unit in batch]

    assert grouped == [unit.text for unit in labels]


def test_long_paragraphs_still_stop_at_the_character_ceiling():
    grouped = list(batches(units(*["слово " * 50] * 40)))

    assert max(len(batch) for batch in grouped) < 400


async def test_every_paragraph_comes_back_translated():
    provider = _Upper()

    done = await translate_units(provider, units("перший", "другий"), "uk", "en")

    assert done.texts == {"p:0": "ПЕРШИЙ", "p:1": "ДРУГИЙ"}


async def test_the_whole_document_goes_in_one_call_when_it_fits():
    provider = _Upper()

    await translate_units(provider, units("перший", "другий", "третій"), "uk", "en")

    assert provider.calls == [3]


async def test_the_provider_is_told_this_is_a_document():
    provider = _Upper()

    await translate_units(provider, units("перший"), "uk", "en")

    assert provider.kinds == ["document"]


async def test_a_short_reply_makes_the_batch_repeat_one_paragraph_at_a_time():
    provider = _DropsOneLine()

    done = await translate_units(provider, units("перший", "другий", "третій"), "uk", "en")

    assert provider.calls == [3, 1, 1, 1]
    assert done.texts == {"p:0": "ПЕРШИЙ", "p:1": "ДРУГИЙ", "p:2": "ТРЕТІЙ"}


async def test_the_tokens_of_a_wasted_answer_are_still_counted():
    provider = _DropsOneLine()

    done = await translate_units(provider, units("перший", "другий"), "uk", "en")

    assert done.input_tokens == 30
    assert done.output_tokens == 60


async def test_a_provider_that_is_down_leaves_every_paragraph_alone():
    provider = _Explodes()

    done = await translate_units(provider, units("перший", "другий"), "uk", "en")

    assert done.texts == {}


async def test_a_provider_that_is_down_is_not_asked_once_per_paragraph():
    provider = _Explodes()

    await translate_units(provider, units(*[f"абзац {n}" for n in range(20)]), "uk", "en")

    assert provider.calls == 1


async def test_a_failure_partway_through_keeps_what_was_already_translated():
    provider = _ExplodesAfter(1)
    long_units = units("я" * 4000, "б" * 4000)

    done = await translate_units(provider, long_units, "uk", "en")

    assert done.texts == {"p:0": "Я" * 4000}


async def test_a_failure_during_the_repeat_stops_the_rest_of_that_batch():
    provider = _DropsThenExplodes(2)

    done = await translate_units(provider, units("перший", "другий", "третій"), "uk", "en")

    assert done.texts == {"p:0": "ПЕРШИЙ"}
    assert provider.attempts == 3


async def test_the_previous_batch_is_offered_as_context_to_the_next():
    provider = _Upper()

    await translate_units(provider, units("я" * 4000, "б" * 4000), "uk", "en")

    assert provider.contexts == [[], ["я" * 4000]]


async def test_the_first_batch_has_no_context():
    provider = _Upper()

    await translate_units(provider, units("перший"), "uk", "en")

    assert provider.contexts == [[]]


async def test_a_document_that_translates_records_the_model_that_did_it():
    provider = _Upper()

    done = await translate_units(provider, units("перший"), "uk", "en")

    assert done.model == "fake-model"


async def test_nothing_to_translate_costs_nothing():
    provider = _Upper()

    done = await translate_units(provider, [], "uk", "en")

    assert provider.calls == [] and done.input_tokens == 0


async def test_a_document_always_goes_to_the_strong_model():
    provider = _Upper()

    await translate_units(provider, units("так"), "uk", "en")

    assert provider.tiers == ["strong"]


async def test_even_one_short_label_goes_to_the_strong_model():
    provider = _Upper()

    await translate_units(provider, units("Ціна", "USD"), "uk", "en")

    assert set(provider.tiers) == {"strong"}


async def test_a_document_out_of_time_stops_calling(monkeypatch):
    provider = _Upper()
    monkeypatch.setattr(document_translation, "BUDGET_SECONDS", -1)

    done = await translate_units(provider, units("перший", "другий"), "uk", "en")

    assert provider.calls == [] and done.texts == {}


async def test_a_repeat_out_of_time_stops_before_the_first_paragraph(monkeypatch):
    provider = _DropsOneLine()
    monkeypatch.setattr(
        document_translation.time, "monotonic", lambda: 0.0 if not provider.calls else 1e9
    )

    done = await translate_units(provider, units("перший", "другий", "третій"), "uk", "en")

    assert provider.calls == [3] and done.texts == {}


async def test_a_document_batch_is_counted_apart_from_chat_messages():
    metrics.emit_summary()
    provider = _Upper()

    await translate_units(provider, units("перший"), "uk", "en")

    assert metrics._windows["document"].ok == 1
    assert metrics._windows["message"].ok == 0
    metrics.emit_summary()


async def test_a_failed_document_call_is_counted_as_a_document_failure():
    metrics.emit_summary()
    provider = _Explodes()

    await translate_units(provider, units("перший"), "uk", "en")

    assert metrics._windows["document"].failed == 1
    metrics.emit_summary()
