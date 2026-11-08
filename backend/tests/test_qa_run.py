from types import SimpleNamespace

from app.core.config import settings
from app.services.translation.factory import create_provider
from qa import run as qa_run
from qa.bot import _OPENING
from qa.conversation import Conversation, Line
from qa.judge import Issue, Judged, LineVerdict, Verdict
from qa.record import Entry, Run
from qa.report import render
from qa.scenarios import LANGUAGES, Persona, Setup

PARTNERS = len(LANGUAGES) - 1

USED = {
    "bot": "claude-sonnet-5-5",
    "judge": "claude-opus-5-5",
    "cheap": "claude-haiku-4-5",
    "strong": "claude-sonnet-5",
}
MOCK = create_provider("mock")


class _Client:
    """Bots open with one line and then end; the judge flags line 1 at `severity`."""

    def __init__(self, severity=None, bot_fails=False, fails_after=None):
        self.severity = severity
        self.bot_fails = bot_fails
        self.fails_after = fails_after
        self.bot_calls = 0
        self.judge_requests = []
        self.messages = self

    async def create(self, **request):
        if "format" in request.get("output_config", {}):
            self.judge_requests.append(request)
            return self._reply(self._verdict(request), tokens=(1000, 500))
        self.bot_calls += 1
        if self.bot_fails:
            raise RuntimeError('"thinking.type.disabled" is not supported')
        if self.fails_after is not None and self.bot_calls > self.fails_after:
            raise RuntimeError("Your credit balance is too low")
        real = [m for m in request["messages"] if m["content"] != _OPENING]
        return self._reply("Bonjour, je cherche un appartement." if not real else "<END>")

    def _verdict(self, request):
        if self.severity is None or "[1]" not in request["messages"][0]["content"]:
            return Verdict(lines=[], summary="").model_dump_json()
        issue = Issue(
            criterion="meaning", severity=self.severity, quote="[", explanation="e", better="b"
        )
        verdict = Verdict(lines=[LineVerdict(line=1, score=3, issues=[issue])], summary="")
        return verdict.model_dump_json()

    @staticmethod
    def _reply(text, tokens=(1000, 100)):
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text=text)],
            stop_reason="end_turn",
            usage=SimpleNamespace(input_tokens=tokens[0], output_tokens=tokens[1]),
        )


async def _bots(client, budget=100.0, per_pair=1):
    said = []
    run = await qa_run.bots(
        qa_run.new_run("fr", 7, USED, replay=False),
        per_pair=per_pair,
        budget=budget,
        bot_client=client,
        judge_client=client,
        provider=MOCK,
        used=USED,
        say=said.append,
    )
    return run, said


def test_refuses_to_run_on_the_mock_provider(monkeypatch):
    monkeypatch.setattr(settings, "translation_provider", "mock")
    monkeypatch.setattr(settings, "anthropic_api_key", "x")

    assert any("TRANSLATION_PROVIDER" in p for p in qa_run.check_setup(USED))
    assert qa_run.main(["bots", "--lang", "fr", "--yes"]) == 2


def test_refuses_to_run_without_a_key(monkeypatch):
    monkeypatch.setattr(settings, "translation_provider", "claude")
    monkeypatch.setattr(settings, "anthropic_api_key", "")
    monkeypatch.setattr(settings, "qa_anthropic_api_key", "")

    assert qa_run.check_setup(USED) == ["neither QA_ANTHROPIC_API_KEY nor ANTHROPIC_API_KEY is set"]


def test_the_testers_use_a_key_of_their_own_when_there_is_one(monkeypatch):
    monkeypatch.setattr(settings, "anthropic_api_key", "app-key")
    monkeypatch.setattr(settings, "qa_anthropic_api_key", "")
    assert qa_run.api_key() == "app-key"

    monkeypatch.setattr(settings, "qa_anthropic_api_key", "qa-key")
    assert qa_run.api_key() == "qa-key"


def test_the_models_come_from_settings_so_the_env_file_can_set_them(monkeypatch):
    monkeypatch.setattr(settings, "qa_bot_model", "claude-haiku-4-5")
    monkeypatch.setattr(settings, "qa_judge_model", "claude-sonnet-5")

    assert qa_run.models()["bot"] == "claude-haiku-4-5"
    assert qa_run.models()["judge"] == "claude-sonnet-5"


def test_refuses_to_run_with_a_model_that_has_no_price(monkeypatch):
    monkeypatch.setattr(settings, "translation_provider", "claude")
    monkeypatch.setattr(settings, "anthropic_api_key", "x")

    problems = qa_run.check_setup({**USED, "judge": "claude-opus-9"})

    assert problems == [
        "claude-opus-9 (judge) has no price in pricing.MODEL_PRICES, so the budget "
        "could not see what it costs"
    ]


def test_the_shipped_defaults_all_have_a_price(monkeypatch):
    monkeypatch.setattr(settings, "translation_provider", "claude")
    monkeypatch.setattr(settings, "anthropic_api_key", "x")
    fields = type(settings).model_fields
    monkeypatch.setattr(settings, "qa_bot_model", fields["qa_bot_model"].default)
    monkeypatch.setattr(settings, "qa_judge_model", fields["qa_judge_model"].default)

    assert qa_run.check_setup(qa_run.models()) == []


async def test_a_run_talks_to_every_other_language_and_judges_each_talk():
    client = _Client()

    run, _ = await _bots(client)

    assert len(run.entries) == PARTNERS
    assert {e.conversation.setup.b.lang for e in run.entries} == {
        "uk", "en", "es", "de", "pl", "ru", "it", "nl", "tr", "ro", "ar"
    }
    assert all(e.judged for e in run.entries) and len(client.judge_requests) == PARTNERS
    assert {e.key for e in run.entries} >= {"7-fr-uk-1", "7-fr-de-1"}


async def test_no_new_conversation_starts_past_the_budget():
    client = _Client()

    run, _ = await _bots(client, budget=0.000001, per_pair=5)

    assert len(run.entries) == qa_run.CONCURRENT_CONVERSATIONS
    assert (run.stopped, run.planned) == ("budget", PARTNERS * 5)


async def test_a_run_cut_short_by_the_budget_says_so_in_its_report():
    run, _ = await _bots(_Client(), budget=0.000001, per_pair=5)

    page = render(run)

    assert "Прогін зупинено достроково: вичерпано ліміт витрат" in page
    planned = PARTNERS * 5
    left = planned - qa_run.CONCURRENT_CONVERSATIONS
    assert f"Не почались: {left} розмов з {planned}" in page


async def test_a_full_run_carries_no_warning():
    run, _ = await _bots(_Client())

    assert run.stopped is None and "зупинено достроково" not in render(run)


async def test_a_conversation_that_breaks_unexpectedly_is_recorded_and_the_run_goes_on(
    monkeypatch,
):
    real = qa_run.run_conversation
    calls = []

    async def sometimes_broken(setup, *args):
        calls.append(setup)
        if len(calls) == 2:
            raise ValueError("lingua blew up")
        return await real(setup, *args)

    monkeypatch.setattr(qa_run, "run_conversation", sometimes_broken)

    run, _ = await _bots(_Client())

    assert len(run.entries) == PARTNERS
    [crashed] = [e for e in run.entries if e.conversation.ended_by == "crashed"]
    assert crashed.conversation.error == "ValueError: lingua blew up"
    assert crashed.judged is None and not crashed.conversation.finished
    assert "розмова зламалась — ValueError: lingua blew up" in render(run)


def test_ctrl_c_saves_what_finished_and_marks_the_run_interrupted(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "translation_provider", "claude")
    monkeypatch.setattr(settings, "anthropic_api_key", "x")
    monkeypatch.setattr(qa_run, "RUNS", tmp_path / "runs")
    monkeypatch.setattr(qa_run, "REGRESSION", tmp_path / "regression")

    async def interrupted(*args):
        raise KeyboardInterrupt

    monkeypatch.setattr(qa_run, "run_conversation", interrupted)

    assert qa_run.main(["bots", "--lang", "fr", "--yes", "--per-pair", "1"]) == 0

    [out] = (tmp_path / "runs").iterdir()
    saved = Run.model_validate_json((out / "run.json").read_text())
    assert saved.stopped == "interrupted" and saved.planned == PARTNERS
    assert "прогін перервано вручну" in (out / "report.html").read_text()


async def test_a_run_whose_first_conversations_all_fail_stops_and_says_why():
    client = _Client(bot_fails=True)

    run, said = await _bots(client, per_pair=5)

    assert len(run.entries) < PARTNERS * 5
    assert run.stopped == "failures" and "thinking.type.disabled" in run.stop_detail
    assert "кілька розмов поспіль впали" in render(run)
    assert any(
        line.startswith("STOPPED: 5 conversations in a row failed")
        and "thinking.type.disabled" in line
        for line in said
    )


async def test_an_unfinished_conversation_is_not_sent_to_the_judge():
    client = _Client(bot_fails=True)

    await _bots(client, per_pair=1)

    assert client.judge_requests == []


async def test_the_run_records_its_models_prices_and_forced_tier(monkeypatch):
    monkeypatch.setattr(settings, "translation_force_tier", "strong")

    run, _ = await _bots(_Client())

    assert run.force_tier == "strong"
    assert run.prices["claude-opus-5-5"] == (4.00, 20.00)
    assert (run.bot_model, run.judge_model) == ("claude-sonnet-5-5", "claude-opus-5-5")


def _entry(key, severity=None, judged=True):
    setup = Setup(
        scenario="rent",
        brief="b",
        a=Persona(lang="fr", manner="m", style="casual", gender="male", goal="g"),
        b=Persona(lang="uk", manner="m", style="auto", gender="female", goal="g"),
        starts="a",
    )
    line = Line(
        side="a", original="salut", source_lang="fr", target_lang="uk", translation="привіт"
    )
    issues = (
        [Issue(criterion="style", severity=severity, quote="привіт", explanation="e", better="b")]
        if severity
        else []
    )
    verdict = Verdict(lines=[LineVerdict(line=1, score=3, issues=issues)], summary="")
    return Entry(
        key=key,
        conversation=Conversation(setup=setup, lines=[line], ended_by="end"),
        judged=Judged(
            verdict=verdict,
            model="m",
            input_tokens=0,
            output_tokens=0,
            unconfirmed=[],
            unscored=[],
        )
        if judged
        else None,
    )


def _run(*entries):
    return Run(
        started_at="2026-10-01T10:00:00",
        focus="fr",
        seed=7,
        bot_model="b",
        judge_model="j",
        translation_models=("c", "s"),
        entries=list(entries),
    )


def test_only_conversations_with_real_findings_enter_the_regression_set(tmp_path):
    run = _run(
        _entry("k-critical", "critical"),
        _entry("k-notable", "notable"),
        _entry("k-minor", "minor"),
        _entry("k-clean"),
        _entry("k-unjudged", "critical", judged=False),
    )

    assert qa_run.keep_for_regression(run, tmp_path) == 2
    assert sorted(p.name for p in tmp_path.iterdir()) == ["k-critical.json", "k-notable.json"]


def test_a_saved_run_reads_back_and_carries_its_report(tmp_path):
    run = _run(_entry("k-1", "critical"))

    out = qa_run.save(run, "<html>report</html>", tmp_path)

    assert out.name == "2026-10-01-1000-fr"
    assert Run.model_validate_json((out / "run.json").read_text()) == run
    assert (out / "report.html").read_text() == "<html>report</html>"


def test_a_replay_takes_only_conversations_that_involve_its_language(tmp_path):
    for key, b_lang in (("k-uk", "uk"), ("k-de", "de")):
        entry = _entry(key, "critical")
        entry.conversation.setup.b.lang = b_lang
        (tmp_path / f"{key}.json").write_text(entry.model_dump_json())
    english = _entry("k-en", "critical")
    english.conversation.setup.a.lang, english.conversation.setup.b.lang = "de", "en"
    (tmp_path / "k-en.json").write_text(english.model_dump_json())

    assert [e.key for e in qa_run.recorded_for("de", tmp_path)] == ["k-de", "k-en"]
    assert [e.key for e in qa_run.recorded_for("uk", tmp_path)] == ["k-uk"]


async def test_a_replay_translates_the_recorded_originals_again_and_calls_no_bot():
    recorded = _entry("k-1", "critical")
    client = _Client(severity="notable")

    run = await qa_run.replay(
        qa_run.new_run("fr", 0, USED, replay=True),
        [recorded],
        budget=10,
        judge_client=client,
        provider=MOCK,
        used=USED,
        say=print,
    )

    [entry] = run.entries
    assert client.bot_calls == 0
    assert entry.key == "k-1" and run.replay
    assert entry.conversation.lines[0].original == "salut"
    assert entry.conversation.lines[0].translation == "[uk] salut"
    assert "RE-TRANSLATION" in client.judge_requests[0]["system"]


def test_main_asks_before_spending_and_stops_on_no(monkeypatch):
    monkeypatch.setattr(settings, "translation_provider", "claude")
    monkeypatch.setattr(settings, "anthropic_api_key", "x")
    monkeypatch.setattr("builtins.input", lambda prompt: "n")

    assert qa_run.main(["bots", "--lang", "fr"]) == 1


def test_the_runs_folder_is_never_committed():
    ignored = open(qa_run.HERE.parent.parent / ".gitignore").read().splitlines()

    assert "backend/qa/runs/" in ignored



async def test_a_replay_gives_each_line_the_recorded_originals_before_it_as_context():
    recorded = _entry("k-1", "critical")
    first = recorded.conversation.lines[0]
    second = first.model_copy(
        update={"side": "b", "original": "добре", "source_lang": "uk", "target_lang": "fr"}
    )
    recorded.conversation.lines.append(second)
    seen = []

    class _Recording:
        async def translate(self, req):
            seen.append(req)
            return await MOCK.translate(req)

    await qa_run.replay(
        qa_run.new_run("fr", 0, USED, replay=True),
        [recorded],
        budget=10,
        judge_client=_Client(),
        provider=_Recording(),
        used=USED,
        say=print,
    )

    assert [req.context for req in seen] == [[], ["Other person: salut"]]
    assert [req.target_lang for req in seen] == ["uk", "fr"]


async def test_a_conversation_with_no_line_is_not_sent_to_the_judge():
    class _EndsAtOnce(_Client):
        async def create(self, **request):
            if "format" in request.get("output_config", {}):
                return await super().create(**request)
            return self._reply("<END>")

    client = _EndsAtOnce()

    run, _ = await _bots(client)

    assert all(e.conversation.lines == [] for e in run.entries)
    assert client.judge_requests == [] and all(e.judged is None for e in run.entries)


async def test_a_run_stops_when_failures_start_halfway_and_says_why():
    client = _Client(fails_after=20)

    run, said = await _bots(client, per_pair=5)

    assert run.entries[0].conversation.finished
    assert len(run.entries) < PARTNERS * 5
    assert run.stopped == "failures" and "credit balance" in run.stop_detail
    assert any(line.startswith("STOPPED: 5 conversations in a row failed") for line in said)
