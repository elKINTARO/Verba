import datetime as dt

from qa.conversation import Conversation, Line
from qa.judge import Issue, Judged, LineVerdict, Unconfirmed, Verdict
from qa.record import Entry, Run
from qa.replay_report import render_replay
from qa.report import (
    LANGUAGES_UA,
    SCENARIOS_UA,
    _n,
    costs,
    effective_score,
    findings,
    most_important,
    render,
)
from qa.scenarios import LANGUAGES, SCENARIOS, Persona, Setup

SETUP = Setup(
    scenario="rent",
    brief="A tenant and a landlord.",
    a=Persona(lang="fr", manner="Slang: x", style="casual", gender="male", goal="g"),
    b=Persona(lang="uk", manner="Literary: y", style="business", gender="female", goal="h"),
    starts="a",
)


def _line(original, translation, side="a", **extra):
    return Line(
        side=side,
        original=original,
        source_lang="fr" if side == "a" else "uk",
        target_lang="uk" if side == "a" else "fr",
        translation=translation,
        model="claude-haiku-4-5",
        input_tokens=1_000_000 if extra.pop("paid", False) else 0,
        **extra,
    )


def _issue(quote, severity="notable", criterion="style", explanation="пояснення"):
    return Issue(
        criterion=criterion, severity=severity, quote=quote, explanation=explanation, better="b"
    )


def _entry(lines, line_verdicts, key="1-fr-uk-1", **extra):
    conversation = Conversation(setup=SETUP, lines=lines, ended_by="end")
    judged = Judged(
        verdict=Verdict(lines=line_verdicts, summary="підсумок"),
        model="claude-opus-5-5",
        input_tokens=0,
        output_tokens=0,
        unconfirmed=extra.pop("unconfirmed", []),
        unscored=extra.pop("unscored", []),
    )
    return Entry(key=key, conversation=conversation, judged=judged, **extra)


def _run(*entries, force_tier=""):
    return Run(
        started_at=dt.datetime(2026, 10, 1, 9, 0),
        focus="fr",
        seed=1,
        bot_model="claude-sonnet-5-5",
        judge_model="claude-opus-5-5",
        translation_models=("claude-haiku-4-5", "claude-sonnet-5"),
        force_tier=force_tier,
        entries=list(entries),
    )


LINES = [_line("salut ça va", "привіт, як справи"), _line("добре", "ça va", side="b")]


def test_bot_text_cannot_inject_markup_into_the_report():
    evil = "<script>alert(1)</script>"
    entry = _entry(
        [_line(evil, "<img src=x onerror=alert(2)>")],
        [LineVerdict(line=1, score=2, issues=[_issue("<img", explanation="<b>bold</b>")])],
        unconfirmed=[Unconfirmed(line=1, issue=_issue("<iframe>"), reason="not_shown")],
    )
    entry.conversation.error = "<svg onload=x>"

    page = render(_run(entry))

    for raw in ("<script>", "<img", "<b>bold", "<iframe>", "<svg"):
        assert raw not in page, raw
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page


def test_critical_findings_come_before_notable_ones():
    entry = _entry(
        LINES,
        [
            LineVerdict(line=1, score=4, issues=[_issue("привіт", explanation="ПОМІТНА")]),
            LineVerdict(
                line=2,
                score=2,
                issues=[_issue("ça va", "critical", "meaning", explanation="КРИТИЧНА")],
            ),
        ],
    )

    page = render(_run(entry))

    assert [f.issue.severity for f in findings(_run(entry))] == ["critical", "notable"]
    assert page.index("КРИТИЧНА") < page.index("ПОМІТНА")


def test_minor_issues_stay_inside_the_conversations():
    minor = _issue("привіт", "minor", explanation="ДРІБНА")
    entry = _entry(LINES, [LineVerdict(line=1, score=4, issues=[minor])])

    page = render(_run(entry))

    assert page.count("ДРІБНА") == 1
    assert page.index("ДРІБНА") > page.index("Усі розмови")


def test_a_forced_tier_is_shown_in_the_report():
    entry = _entry(LINES, [])

    assert "TRANSLATION_FORCE_TIER=strong" in render(_run(entry, force_tier="strong"))
    assert "TRANSLATION_FORCE_TIER" not in render(_run(entry))


def test_a_score_is_capped_by_its_worst_issue():
    assert effective_score(LineVerdict(line=1, score=5, issues=[_issue("x", "critical")])) == 2
    assert effective_score(LineVerdict(line=1, score=5, issues=[_issue("x", "notable")])) == 4
    assert effective_score(LineVerdict(line=1, score=3, issues=[_issue("x", "minor")])) == 3
    assert effective_score(LineVerdict(line=1, score=5, issues=[])) == 5


def test_the_average_uses_capped_scores():
    entry = _entry(LINES, [LineVerdict(line=1, score=5, issues=[_issue("привіт", "critical")])])

    assert "<strong>2.0</strong> з 5" in render(_run(entry))


def test_costs_are_split_by_part_and_include_failed_attempts():
    entry = _entry([_line("salut", "привіт", paid=True)], [], failed_judge_input_tokens=1_000_000)
    entry.conversation.failed_bot_output_tokens = 1_000_000
    entry.conversation.lines[0].bot_input_tokens = 1_000_000

    spent = costs(_run(entry))

    assert spent["переклад"] == (1.0, 0)
    assert spent["боти"] == (12.0, 0)
    assert spent["суддя"] == (4.0, 0)


def test_tokens_of_a_model_nobody_priced_are_shown_not_hidden():
    entry = _entry([_line("salut", "привіт", paid=True)], [])
    entry.conversation.lines[0].model = "claude-unknown"

    assert costs(_run(entry))["переклад"] == (0.0, 1_000_000)
    assert "1000000 токенів без ціни" in render(_run(entry))


def test_what_went_wrong_is_listed_in_the_technical_block():
    entry = _entry(
        LINES,
        [LineVerdict(line=1, score=5, issues=[])],
        unscored=[2],
        unconfirmed=[Unconfirmed(line=1, issue=_issue("вигадано"), reason="not_shown")],
    )
    broken = Entry(
        key="1-fr-uk-2",
        conversation=Conversation(setup=SETUP, lines=[], ended_by="bot_error", error="Boom: 529"),
        judge_error=None,
    )

    page = render(_run(entry, broken))
    technical = page[page.index("Технічний блок") :]

    assert "суддя не оцінив репліки 2" in technical
    assert "«вигадано»" in technical and "not_shown" in technical
    assert "бот не відповів — Boom: 529" in technical
    assert "Не завершились через збій бота" in page


def test_the_quote_is_highlighted_whatever_its_spacing():
    entry = _entry(LINES, [LineVerdict(line=1, score=3, issues=[_issue("ПРИВІТ,   як")])])

    assert "<mark>привіт, як</mark>" in render(_run(entry))


def test_a_replay_names_what_got_worse_and_what_got_better():
    before = _run(
        _entry(
            LINES,
            [
                LineVerdict(line=1, score=4, issues=[_issue("привіт", "notable", "style")]),
                LineVerdict(line=2, score=5, issues=[]),
            ],
        )
    )
    after = _run(
        _entry(
            [_line("salut ça va", "вітаю, як ся маєш"), _line("добре", "ça va mal", side="b")],
            [
                LineVerdict(line=1, score=5, issues=[]),
                LineVerdict(line=2, score=2, issues=[_issue("mal", "critical", "meaning")]),
            ],
        )
    )

    page = render_replay(before, after)

    assert "Критичних було 0, стало 1" in page and "<strong>Нових: 1</strong>" in page
    assert "Виправлено: 1" in page
    new = page[page.index("Нові проблеми") : page.index("Лишились")]
    assert "ça va mal" in new and "ça va</p>" in new


def test_numbers_agree_with_their_nouns():
    forms = ("розмова", "розмови", "розмов")

    assert [_n(n, forms) for n in (1, 2, 5, 11, 12, 21, 22, 45)] == [
        "1 розмова",
        "2 розмови",
        "5 розмов",
        "11 розмов",
        "12 розмов",
        "21 розмова",
        "22 розмови",
        "45 розмов",
    ]


def test_every_language_and_scenario_has_a_ukrainian_name():
    assert set(LANGUAGES) == set(LANGUAGES_UA)
    assert {s.key for s in SCENARIOS} == set(SCENARIOS_UA)


def _critical_on_line_1(key="1-fr-uk-1", **extra):
    return _entry(
        LINES,
        [LineVerdict(line=1, score=2, issues=[_issue("привіт", "critical", "meaning")])],
        key=key,
        **extra,
    )


def test_a_judge_that_failed_on_replay_fixes_nothing():
    before = _run(_critical_on_line_1())
    failed = Entry(
        key="1-fr-uk-1",
        conversation=Conversation(setup=SETUP, lines=LINES, ended_by="end"),
        judge_error="APIConnectionError: boom",
    )

    page = render_replay(before, _run(failed))

    assert "Критичних було 0, стало 0" in page and "Виправлено: 0" in page
    assert "Не перевірено: 1" in page
    assert "суддя не відповів — APIConnectionError: boom" in page


def test_a_line_the_judge_skipped_on_replay_is_not_checked():
    before = _run(_critical_on_line_1())
    after = _run(_entry(LINES, [LineVerdict(line=2, score=5, issues=[])], unscored=[1]))

    page = render_replay(before, after)

    assert "Виправлено: 0" in page and "суддя не оцінив цю репліку" in page


def test_a_conversation_missing_from_the_replay_is_listed_not_counted():
    before = _run(_critical_on_line_1(), _critical_on_line_1(key="1-fr-uk-2"))
    after = _run(_critical_on_line_1())

    page = render_replay(before, after)

    assert "Критичних було 1, стало 1" in page and "Лишилось: 1" in page
    vanished = page[page.index("Розмови з набору, яких немає") :]
    assert "1-fr-uk-2" in vanished


def test_replay_totals_count_issues_the_way_the_ordinary_report_does():
    two = [
        _issue("привіт", "critical", "meaning"),
        _issue("як справи", "critical", "meaning"),
    ]
    before = _run(_entry(LINES, [LineVerdict(line=1, score=1, issues=two)]))
    after = _run(_entry(LINES, [LineVerdict(line=1, score=5, issues=[])]))

    assert "Критичних помилок: 2" in render(before)
    assert "Критичних було 2, стало 0" in render_replay(before, after)


def _finding_entry(key, b_lang, issues_by_line):
    setup = SETUP.model_copy(update={"b": SETUP.b.model_copy(update={"lang": b_lang})})
    lines = [_line(f"o{n}", f"t{n} текст") for n in range(1, len(issues_by_line) + 1)]
    verdicts = [
        LineVerdict(line=n, score=3, issues=[issue])
        for n, issue in enumerate(issues_by_line, start=1)
    ]
    entry = _entry(lines, verdicts, key=key)
    entry.conversation.setup = setup
    return entry


def test_the_summary_names_different_problems_not_one_problem_three_times():
    same = _finding_entry(
        "1-fr-uk-1",
        "uk",
        [_issue("t1", "notable", "style", explanation=f"tu/vous {n}") for n in range(3)],
    )
    other = _finding_entry("2-fr-de-1", "de", [_issue("t1", "notable", "gender")])

    top = most_important(findings(_run(same, other)))

    assert len(top) == 3
    assert {(f.entry.key, f.issue.criterion) for f in top[:2]} == {
        ("1-fr-uk-1", "style"),
        ("2-fr-de-1", "gender"),
    }


def test_a_critical_finding_is_never_pushed_out_for_variety():
    criticals = _finding_entry("2-fr-uk-1", "uk", [_issue("t1", "critical", "meaning")] * 3)
    notable = _finding_entry("1-fr-de-1", "de", [_issue("t1", "notable", "gender")])

    top = most_important(findings(_run(criticals, notable)))

    assert [f.issue.severity for f in top] == ["critical"] * 3


def test_minor_findings_never_make_the_summary():
    minor = _finding_entry("1-fr-uk-1", "uk", [_issue("t1", "minor", "naturalness")])

    assert most_important(findings(_run(minor))) == []


def test_a_report_rendered_later_charges_the_prices_of_the_day_it_ran():
    entry = _entry([_line("salut", "привіт", paid=True)], [])
    run = _run(entry)
    run.prices = {"claude-haiku-4-5": (0.5, 0.0)}

    assert costs(run)["переклад"] == (0.5, 0)
