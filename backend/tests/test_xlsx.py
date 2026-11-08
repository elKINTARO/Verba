import zipfile
from io import BytesIO

import pytest

from app.core.errors import DocumentUnreadableError
from app.services.documents.xlsx import extract, rebuild

S = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"


def shared_strings(*items: str) -> str:
    return f'<sst xmlns="{S}" count="{len(items)}">{"".join(items)}</sst>'


def item(text: str) -> str:
    return f"<si><t>{text}</t></si>"


def sheet(*cells: str) -> str:
    return f'<worksheet xmlns="{S}"><sheetData><row>{"".join(cells)}</row></sheetData></worksheet>'


def shared_cell(ref: str, index: int) -> str:
    return f'<c r="{ref}" t="s"><v>{index}</v></c>'


def number_cell(ref: str, value: str) -> str:
    return f'<c r="{ref}"><v>{value}</v></c>'


def formula_cell(ref: str, formula: str, value: str) -> str:
    return f'<c r="{ref}"><f>{formula}</f><v>{value}</v></c>'


def inline_cell(ref: str, text: str) -> str:
    return f'<c r="{ref}" t="inlineStr"><is><t>{text}</t></is></c>'


def xlsx(strings: str | None = None, sheets: dict[str, str] | None = None) -> bytes:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("xl/workbook.xml", f'<workbook xmlns="{S}"/>')
        archive.writestr("xl/styles.xml", "<styleSheet/>")
        if strings is not None:
            archive.writestr("xl/sharedStrings.xml", strings)
        for name, content in (sheets or {"xl/worksheets/sheet1.xml": sheet()}).items():
            archive.writestr(name, content)
    return buffer.getvalue()


def entry(data: bytes, name: str) -> bytes:
    with zipfile.ZipFile(BytesIO(data)) as archive:
        return archive.read(name)


def texts(data: bytes) -> list[str]:
    return [unit.text for unit in extract(data).units]


def test_a_label_is_read_from_the_shared_strings():
    data = xlsx(shared_strings(item("Найменування"), item("Ціна")))

    assert texts(data) == ["Найменування", "Ціна"]


def test_a_label_used_in_forty_cells_is_still_one_string_to_translate():
    cells = [shared_cell(f"A{row}", 0) for row in range(1, 41)]
    data = xlsx(
        shared_strings(item("Разом")),
        sheets={"xl/worksheets/sheet1.xml": sheet(*cells)},
    )

    assert extract(data).unit_count == 1


def test_a_label_used_in_two_sheets_is_still_one_string_to_translate():
    data = xlsx(
        shared_strings(item("Разом")),
        sheets={
            "xl/worksheets/sheet1.xml": sheet(shared_cell("A1", 0)),
            "xl/worksheets/sheet2.xml": sheet(shared_cell("A1", 0)),
        },
    )

    assert extract(data).unit_count == 1


def test_a_cell_split_into_runs_by_formatting_is_one_string():
    rich = "<si><r><t>Загальна </t></r><r><t>сума</t></r></si>"
    data = xlsx(shared_strings(rich))

    assert texts(data) == ["Загальна сума"]


def test_a_translated_cell_split_into_runs_keeps_only_the_translation():
    rich = "<si><r><t>Загальна </t></r><r><t>сума</t></r></si>"
    data = xlsx(shared_strings(rich))
    unit_id = extract(data).units[0].id

    assert texts(rebuild(data, {unit_id: "Total"})) == ["Total"]


def test_a_phonetic_guide_is_not_mistaken_for_the_cell_text():
    with_ruby = "<si><t>東京</t><rPh sb='0' eb='2'><t>とうきょう</t></rPh></si>"
    data = xlsx(shared_strings(with_ruby))

    assert texts(data) == ["東京"]


def test_numbers_and_formulas_are_not_offered_for_translation():
    data = xlsx(
        shared_strings(item("Разом")),
        sheets={
            "xl/worksheets/sheet1.xml": sheet(
                shared_cell("A1", 0),
                number_cell("B1", "1250"),
                formula_cell("C1", "SUM(B1:B9)", "1250"),
            )
        },
    )

    assert texts(data) == ["Разом"]


def test_an_inline_string_is_read_from_the_sheet():
    data = xlsx(sheets={"xl/worksheets/sheet1.xml": sheet(inline_cell("A1", "Готівка"))})

    assert texts(data) == ["Готівка"]


def test_addresses_say_which_part_the_string_came_from():
    data = xlsx(
        shared_strings(item("Разом")),
        sheets={"xl/worksheets/sheet1.xml": sheet(inline_cell("A1", "Готівка"))},
    )

    assert [unit.id for unit in extract(data).units] == [
        "xl/sharedStrings.xml:si:0",
        "xl/worksheets/sheet1.xml:is:0",
    ]


def test_the_addresses_do_not_depend_on_the_order_the_file_was_zipped_in():
    first = sheet(inline_cell("A1", "Перша"))
    second = sheet(inline_cell("A1", "Друга"))
    in_order = xlsx(
        sheets={"xl/worksheets/sheet1.xml": first, "xl/worksheets/sheet2.xml": second}
    )
    reversed_order = xlsx(
        sheets={"xl/worksheets/sheet2.xml": second, "xl/worksheets/sheet1.xml": first}
    )

    assert texts(in_order) == texts(reversed_order) == ["Перша", "Друга"]


def test_the_translation_replaces_the_label():
    data = xlsx(shared_strings(item("Найменування")))

    result = rebuild(data, {"xl/sharedStrings.xml:si:0": "Item"})

    assert texts(result) == ["Item"]


def test_translating_one_shared_string_changes_every_cell_that_uses_it():
    data = xlsx(
        shared_strings(item("Разом")),
        sheets={
            "xl/worksheets/sheet1.xml": sheet(shared_cell("A1", 0), shared_cell("A2", 0))
        },
    )

    result = rebuild(data, {"xl/sharedStrings.xml:si:0": "Total"})

    assert entry(result, "xl/worksheets/sheet1.xml") == entry(data, "xl/worksheets/sheet1.xml")
    assert texts(result) == ["Total"]


def test_a_formula_is_still_a_formula_afterwards():
    sheet_xml = sheet(shared_cell("A1", 0), formula_cell("C1", "SUM(B1:B9)", "1250"))
    data = xlsx(
        shared_strings(item("Разом")),
        sheets={"xl/worksheets/sheet1.xml": sheet_xml},
    )

    result = rebuild(data, {"xl/sharedStrings.xml:si:0": "Total"})

    assert b"<f>SUM(B1:B9)</f>" in entry(result, "xl/worksheets/sheet1.xml")


def test_a_number_is_still_a_number_afterwards():
    sheet_xml = sheet(shared_cell("A1", 0), number_cell("B1", "1250"))
    data = xlsx(
        shared_strings(item("Разом")),
        sheets={"xl/worksheets/sheet1.xml": sheet_xml},
    )

    result = rebuild(data, {"xl/sharedStrings.xml:si:0": "Total"})

    assert b'<c r="B1"><v>1250</v></c>' in entry(result, "xl/worksheets/sheet1.xml")


def test_the_pointer_from_a_cell_to_its_shared_string_is_left_alone():
    sheet_xml = sheet(shared_cell("A1", 1))
    data = xlsx(
        shared_strings(item("Перший"), item("Другий")),
        sheets={"xl/worksheets/sheet1.xml": sheet_xml},
    )

    result = rebuild(data, {"xl/sharedStrings.xml:si:1": "Second"})

    assert b'<c r="A1" t="s"><v>1</v></c>' in entry(result, "xl/worksheets/sheet1.xml")


def test_an_inline_string_can_be_translated_too():
    data = xlsx(sheets={"xl/worksheets/sheet1.xml": sheet(inline_cell("A1", "Готівка"))})

    result = rebuild(data, {"xl/worksheets/sheet1.xml:is:0": "Cash"})

    assert texts(result) == ["Cash"]


def test_every_entry_of_the_source_workbook_is_in_the_result():
    data = xlsx(shared_strings(item("Разом")))

    result = rebuild(data, {"xl/sharedStrings.xml:si:0": "Total"})

    with zipfile.ZipFile(BytesIO(result)) as rebuilt, zipfile.ZipFile(BytesIO(data)) as source:
        assert rebuilt.namelist() == source.namelist()
    assert entry(result, "xl/styles.xml") == entry(data, "xl/styles.xml")


def test_a_string_with_no_translation_keeps_its_own_words():
    data = xlsx(shared_strings(item("Перший"), item("Другий")))

    result = rebuild(data, {"xl/sharedStrings.xml:si:1": "Second"})

    assert texts(result) == ["Перший", "Second"]


def test_a_translation_may_begin_and_end_with_a_space():
    data = xlsx(shared_strings(item("Разом")))

    result = rebuild(data, {"xl/sharedStrings.xml:si:0": " Total "})

    assert texts(result) == [" Total "]
    assert b'xml:space="preserve"' in entry(result, "xl/sharedStrings.xml")


def test_a_workbook_with_no_shared_strings_is_still_readable():
    data = xlsx(sheets={"xl/worksheets/sheet1.xml": sheet(inline_cell("A1", "Готівка"))})

    assert texts(data) == ["Готівка"]


def test_something_that_is_not_a_zip_is_refused():
    with pytest.raises(DocumentUnreadableError):
        extract(b"not a zip")


def test_a_zip_that_is_not_a_workbook_is_refused():
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("hello.txt", "hi")

    with pytest.raises(DocumentUnreadableError):
        extract(buffer.getvalue())


def test_the_result_is_an_xlsx_document():
    assert extract(xlsx(shared_strings(item("Разом")))).kind == "xlsx"
