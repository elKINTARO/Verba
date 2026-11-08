import pytest

from app.services.documents.model import Document, TextUnit, clean


def unit(text: str, unit_id: str = "p:1") -> TextUnit:
    return TextUnit(id=unit_id, text=text)


def test_a_paragraph_of_words_is_translated():
    assert unit("Сторони домовились про таке").translatable


def test_an_empty_paragraph_is_not():
    assert not unit("").translatable


def test_a_paragraph_of_whitespace_is_not():
    assert not unit("   \n\t  ").translatable


def test_a_zero_width_space_is_not_content_either():
    assert not unit("​​").translatable


def test_a_money_cell_is_not_translated():
    assert not unit("1 250,00").translatable


def test_a_date_and_a_percentage_are_not_either():
    assert not unit("2026-09-02").translatable
    assert not unit("-4,7%").translatable


def test_a_number_with_a_unit_beside_it_is_translated():
    assert unit("12 кг").translatable


def test_an_abbreviation_of_letters_is_translated():
    assert unit("N/A").translatable


def test_only_the_units_worth_translating_are_offered():
    document = Document(
        kind="xlsx",
        units=[
            unit("Найменування", "c:A1"),
            unit("1 250,00", "c:B1"),
            unit("", "c:C1"),
            unit("Разом", "c:A2"),
        ],
    )

    assert [u.id for u in document.to_translate] == ["c:A1", "c:A2"]


def test_the_counts_measure_what_a_press_will_actually_cost():
    document = Document(
        kind="docx",
        units=[unit("Привіт", "p:1"), unit("", "p:2"), unit("42", "p:3")],
    )

    assert document.unit_count == 1
    assert document.character_count == len("Привіт")


def test_two_units_may_not_share_an_address():
    with pytest.raises(ValueError):
        Document(kind="docx", units=[unit("Перший", "p:1"), unit("Другий", "p:1")])


def test_the_original_text_is_never_altered_by_holding_it():
    raw = "  Сторони домовились  "

    assert unit(raw).text == raw


def test_ordinary_text_comes_through_cleaning_untouched():
    raw = "Сторони домовились — 1 250,00 €\tабо\nбільше\r\n"

    assert clean(raw) == raw


def test_an_emoji_survives_cleaning():
    assert clean("Готово 🎉") == "Готово 🎉"


def test_half_a_character_is_removed():
    assert clean("Привіт\ud800світ") == "Привітсвіт"


def test_text_holding_half_a_character_can_be_written_to_a_file():
    clean("Привіт\ud800").encode("utf-8")


def test_a_control_character_no_document_can_hold_is_removed():
    assert clean("Ціна\x00 12") == "Ціна 12"


def test_the_characters_a_document_can_hold_are_kept():
    assert clean("рядок\tодин\nдва\r") == "рядок\tодин\nдва\r"
