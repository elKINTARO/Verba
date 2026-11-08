import codecs

import pytest

from app.core.errors import DocumentUnreadableError
from app.services.documents.plain import (
    extract_csv,
    extract_text,
    rebuild_csv,
    rebuild_text,
)


def texts(document):
    return [unit.text for unit in document.units]


def test_each_line_is_its_own_unit():
    data = "Перший рядок\nДругий рядок\nТретій".encode()

    assert texts(extract_text(data)) == ["Перший рядок", "Другий рядок", "Третій"]


def test_an_empty_line_keeps_its_place():
    data = "Перший\n\nТретій".encode()

    assert texts(extract_text(data)) == ["Перший", "", "Третій"]


def test_a_windows_file_is_read_without_carriage_returns_in_the_text():
    data = "Перший\r\nДругий".encode()

    assert texts(extract_text(data)) == ["Перший", "Другий"]


def test_a_windows_file_is_still_a_windows_file_afterwards():
    data = "Перший\r\nДругий".encode()

    result = rebuild_text(data, {"line:0": "First"})

    assert b"First\r\n" in result
    assert b"First\n" not in result.replace(b"\r\n", b"")


def test_a_unix_file_does_not_gain_carriage_returns():
    data = "Перший\nДругий".encode()

    assert b"\r" not in rebuild_text(data, {"line:0": "First"})


def test_the_number_of_lines_out_equals_the_number_of_lines_in():
    data = "Один\nДва\nТри\nЧотири\n".encode()

    result = rebuild_text(data, {"line:1": "Two"})

    assert result.decode().splitlines() == ["Один", "Two", "Три", "Чотири"]


def test_a_line_with_no_translation_keeps_its_own_words():
    data = "Перший\nДругий".encode()

    assert rebuild_text(data, {"line:1": "Second"}).decode() == "Перший\nSecond"


def test_trailing_spaces_on_a_line_are_not_quietly_tidied_away():
    data = "  Перший  \nДругий".encode()

    assert texts(extract_text(data))[0] == "  Перший  "
    assert rebuild_text(data, {}).decode() == "  Перший  \nДругий"


def test_a_windows_1251_file_is_read():
    data = "Найменування\nЦіна".encode("cp1251")

    assert texts(extract_text(data)) == ["Найменування", "Ціна"]


def test_a_windows_1251_file_comes_back_as_utf_8_excel_can_open():
    data = "Найменування".encode("cp1251")

    result = rebuild_text(data, {"line:0": "Item"})

    assert result.startswith(codecs.BOM_UTF8)


def test_a_byte_order_mark_is_not_read_as_part_of_the_first_word():
    data = codecs.BOM_UTF8 + "Найменування".encode()

    assert texts(extract_text(data)) == ["Найменування"]


def test_a_file_that_had_a_byte_order_mark_still_has_one():
    data = codecs.BOM_UTF8 + "Найменування".encode()

    assert rebuild_text(data, {"line:0": "Item"}).startswith(codecs.BOM_UTF8)


def test_a_plain_utf_8_file_does_not_gain_a_byte_order_mark():
    data = "Найменування".encode()

    assert not rebuild_text(data, {"line:0": "Item"}).startswith(codecs.BOM_UTF8)


def test_the_result_is_a_text_document():
    assert extract_text(b"hello").kind == "text"


def test_each_csv_field_is_its_own_unit():
    data = "Найменування,Ціна\nОлівець,12".encode()

    assert texts(extract_csv(data)) == ["Найменування", "Ціна", "Олівець", "12"]


def test_numbers_in_a_csv_are_not_offered_for_translation():
    data = "Найменування,Ціна\nОлівець,12,50".encode()

    assert [unit.text for unit in extract_csv(data).to_translate] == [
        "Найменування",
        "Ціна",
        "Олівець",
    ]


def test_a_semicolon_export_keeps_its_semicolons():
    data = "Найменування;Ціна\nОлівець;12".encode()

    result = rebuild_csv(data, {"cell:0:0": "Item"})

    assert result.decode().splitlines()[0] == "Item;Ціна"


def test_a_comma_export_keeps_its_commas():
    data = "Найменування,Ціна\nОлівець,12".encode()

    result = rebuild_csv(data, {"cell:0:0": "Item"})

    assert result.decode().splitlines()[0] == "Item,Ціна"


def test_a_windows_csv_is_still_a_windows_csv_afterwards():
    data = "Найменування;Ціна\r\nОлівець;12\r\n".encode()

    result = rebuild_csv(data, {"cell:0:0": "Item"})

    assert result == "Item;Ціна\r\nОлівець;12\r\n".encode()


def test_a_translation_never_lands_in_the_wrong_column():
    data = "Найменування,Ціна,Кількість\nОлівець,12,3".encode()

    result = rebuild_csv(data, {"cell:0:2": "Quantity"})

    assert result.decode().splitlines()[0] == "Найменування,Ціна,Quantity"


def test_the_number_of_rows_and_columns_survives():
    data = "a,b,c\n1,2,3\n4,5,6".encode()

    rows = [line.split(",") for line in rebuild_csv(data, {}).decode().splitlines()]

    assert [len(row) for row in rows] == [3, 3, 3]


def test_a_field_holding_the_delimiter_stays_one_field():
    data = 'Найменування,Опис\nОлівець,"червоний, м' + "'" + 'який"'
    document = extract_csv(data.encode())

    assert texts(document)[3] == "червоний, м'який"


def test_a_field_holding_a_newline_stays_one_field():
    data = 'Опис\n"перший рядок\nдругий рядок"'.encode()

    assert texts(extract_csv(data))[1] == "перший рядок\nдругий рядок"


def test_a_windows_1251_table_is_read():
    data = "Найменування;Ціна\nОлівець;12".encode("cp1251")

    assert texts(extract_csv(data))[0] == "Найменування"


def test_a_table_that_came_from_excel_goes_back_readable_by_excel():
    data = "Найменування;Ціна".encode("cp1251")

    assert rebuild_csv(data, {"cell:0:0": "Item"}).startswith(codecs.BOM_UTF8)


def test_the_result_is_a_csv_document():
    assert extract_csv(b"a,b").kind == "csv"


def test_bytes_that_are_not_text_in_any_encoding_are_refused():
    with pytest.raises(DocumentUnreadableError):
        extract_text(b"\x98")
