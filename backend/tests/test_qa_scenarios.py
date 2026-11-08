from typing import get_args

from app.schemas.chat import StylePreference
from app.schemas.user import ReadingLanguage
from qa.scenarios import LANGUAGES, MANNERS, STYLES, plan_pair


def _personas(plans):
    return [p for plan in plans for p in (plan.a, plan.b)]


def test_every_manner_and_style_meets_every_pair():
    for other in LANGUAGES:
        if other == "fr":
            continue
        personas = _personas(plan_pair("fr", other, count=5, seed=7))

        assert {p.manner for p in personas} == set(MANNERS), other
        assert {p.style for p in personas} == set(STYLES), other


def test_the_smallest_run_that_promises_it_still_keeps_it():
    personas = _personas(plan_pair("fr", "uk", count=4, seed=3))

    assert {p.manner for p in personas} == set(MANNERS)


def test_the_same_seed_plans_the_same_run():
    assert plan_pair("fr", "uk", seed=1) == plan_pair("fr", "uk", seed=1)
    assert plan_pair("fr", "uk", seed=1) != plan_pair("fr", "uk", seed=2)


def test_each_bot_writes_its_own_language():
    for plan in plan_pair("fr", "de"):
        assert (plan.a.lang, plan.b.lang) == ("fr", "de")


def test_no_scenario_repeats_within_a_pair():
    plans = plan_pair("fr", "uk", count=5)

    assert len({plan.scenario for plan in plans}) == 5


def test_both_sides_get_to_open_the_conversation():
    assert {plan.starts for plan in plan_pair("fr", "uk")} == {"a", "b"}


def test_the_languages_and_styles_are_the_apps_own_lists():
    assert LANGUAGES == get_args(ReadingLanguage)
    assert STYLES == get_args(StylePreference)


def test_the_typos_manner_asks_for_typos_in_every_message():
    [typos] = [m for m in MANNERS if m.startswith("Typos")]

    assert "EVERY message has two to four" in typos
