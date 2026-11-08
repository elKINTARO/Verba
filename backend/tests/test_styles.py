import json
import re
import typing
from pathlib import Path

import pytest

from pydantic import ValidationError

from app.schemas.chat import StylePreference, StylePreferenceUpdate
from app.services.translation.base import TranslationRequest
from app.services.translation.prompts import STYLE_GUIDANCE, build_prompt
from app.services.translation.router import choose_tier

STYLES = list(typing.get_args(StylePreference))
_MOBILE = Path(__file__).resolve().parents[2] / "mobile"
_SLUG_MAX = 16


def test_there_is_a_style_set_at_all():
    assert set(STYLES) >= {"auto", "business", "casual"}


@pytest.mark.parametrize("style", STYLES)
def test_every_style_has_model_guidance(style):
    assert style in STYLE_GUIDANCE
    assert STYLE_GUIDANCE[style].strip()


@pytest.mark.parametrize("style", STYLES)
def test_every_style_reaches_the_prompt(style):
    system = build_prompt(
        TranslationRequest(text="hi", source_lang="en", target_lang="uk", style=style)
    ).system
    assert STYLE_GUIDANCE[style] in system


@pytest.mark.parametrize("style", STYLES)
def test_every_slug_fits_the_column(style):
    assert len(style) <= _SLUG_MAX


def test_auto_names_every_other_register():
    auto = STYLE_GUIDANCE["auto"].lower()
    for style in STYLES:
        if style != "auto":
            assert style in auto, f"`auto` guidance does not mention {style!r}"


@pytest.mark.parametrize("style", STYLES)
def test_every_style_has_a_tier(style):
    assert choose_tier("short text", style) in {"cheap", "strong"}


RETIRED = ("formal", "concise")


@pytest.mark.parametrize("retired", RETIRED)
def test_a_retired_slug_would_break_reading_the_chat_list(retired):
    with pytest.raises(ValidationError):
        StylePreferenceUpdate(style_preference=retired)


@pytest.mark.parametrize("retired", RETIRED)
def test_a_message_sent_under_a_retired_style_still_translates(retired):
    system = build_prompt(
        TranslationRequest(text="hi", source_lang="en", target_lang="uk", style=retired)
    ).system

    assert STYLE_GUIDANCE["auto"] in system
    assert choose_tier("hi", retired) in {"cheap", "strong"}


def _mobile(name: str) -> str:
    return (_MOBILE / name).read_text(encoding="utf-8")


@pytest.mark.parametrize("retired", RETIRED)
def test_a_retired_style_is_left_nowhere(retired):
    assert retired not in STYLES
    assert f'value: "{retired}"' not in _mobile("components/StylePicker.tsx")
    assert f"style_{retired}:" not in _mobile("i18n/strings.ts")
    assert f"style_{retired}_hint:" not in _mobile("i18n/strings.ts")


@pytest.mark.parametrize("style", STYLES)
def test_every_style_is_in_the_mobile_union(style):
    union = re.search(r"export type StylePreference =([^;]+);", _mobile("types/chat.ts"))
    assert union, "StylePreference union not found"
    assert f'"{style}"' in union.group(1)


@pytest.mark.parametrize("style", STYLES)
def test_every_style_is_offered_in_the_picker(style):
    assert f'value: "{style}"' in _mobile("components/StylePicker.tsx")


def _assert_translated_everywhere(key: str) -> None:
    strings = _mobile("i18n/strings.ts")
    langs = re.search(r"export const UI_LANGS = \[([^\]]+)\]", strings)
    assert langs
    codes = re.findall(r'"([a-z]{2})"', langs.group(1))

    block = re.search(rf"\n  {key}: \{{(.*?)\n  \}},", strings, re.S)
    assert block, f"no i18n entry {key}"
    for code in codes:
        value = re.search(rf'\b{code}: ("(?:[^"\\]|\\.)*")', block.group(1))
        assert value, f"{key} has no {code} text"
        assert json.loads(value.group(1)).strip(), f"{key}.{code} is empty"


@pytest.mark.parametrize("style", STYLES)
def test_every_style_has_a_label_in_every_language(style):
    _assert_translated_everywhere(f"style_{style}")


@pytest.mark.parametrize("style", STYLES)
def test_every_style_explains_itself_in_every_language(style):
    _assert_translated_everywhere(f"style_{style}_hint")


@pytest.mark.parametrize("style", STYLES)
def test_every_picker_row_shows_that_description(style):
    row = re.search(
        rf'\{{ value: "{style}",([^}}]*)\}}', _mobile("components/StylePicker.tsx")
    )
    assert row, f"no picker row for {style}"
    assert f'hint: "style_{style}_hint"' in row.group(1)


CHOSEN = [s for s in STYLES if s != "auto"]


def _system(style):
    return build_prompt(
        TranslationRequest(text="hi", source_lang="uk", target_lang="en", style=style)
    ).system


@pytest.mark.parametrize("style", CHOSEN)
def test_a_chosen_style_is_never_told_to_keep_the_sources_register(style):
    system = _system(style)

    assert "Preserve meaning, tone, and register" not in system
    assert "The register is NOT the source's" in system


@pytest.mark.parametrize("style", CHOSEN)
def test_a_chosen_style_hears_of_no_other_style_so_it_never_writes_them_all(style):
    system = _system(style).lower()

    others = [o for o in CHOSEN if o != style and re.search(rf"\b{o}\b", system)]
    assert others == []
    assert "one translation" in system


@pytest.mark.parametrize("style", CHOSEN)
def test_the_rule_that_hands_over_the_register_comes_before_the_style_itself(style):
    system = _system(style)

    assert system.index("The register is NOT the source's") < system.index(STYLE_GUIDANCE[style])


def test_the_original_style_keeps_the_sources_register():
    system = _system("auto")

    assert "Preserve meaning, tone, and register" in system
    assert "NOT the source's" not in system


def test_a_style_nobody_knows_is_read_as_the_original():
    assert _system("retired-style") == _system("auto")


def test_gentle_softens_the_words_but_adds_nothing_of_its_own():
    gentle = STYLE_GUIDANCE["gentle"]

    assert "never the facts" in gentle
    assert "no request, question or sentence of your own" in gentle


def test_blunt_invents_no_insults_and_hides_none():
    blunt = STYLE_GUIDANCE["blunt"]

    assert "Never invent insults or profanity" in blunt
    assert "never sand down any the source already carries" in blunt


def test_casual_is_friendly_but_adds_no_content_of_its_own():
    casual = STYLE_GUIDANCE["casual"]

    assert "warm" in casual
    assert "never in extra content" in casual


def test_blunt_carries_the_feeling_but_only_in_the_wording():
    blunt = STYLE_GUIDANCE["blunt"]

    assert "emotional" in blunt
    assert "never add a command, demand, question, accusation, threat or fact" in blunt


def test_the_style_is_never_announced_in_the_reply():
    assert "labels" in _system("gentle")
