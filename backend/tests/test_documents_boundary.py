import ast
from pathlib import Path

import pytest

from app.core.errors import DocumentTooLargeError, UnsupportedFileError
from app.services import documents
from app.services.documents import limits
from app.services.media import DOCX, XLSX
from bombs import docx_holding
from pdfs import pdf_with

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

ALLOWED_OUTSIDE = {("app/services/media.py", "zipfile")}

FORBIDDEN = ("zipfile", "pypdf", "xml.etree", "xml.dom", "xml.sax")

APP = Path(__file__).resolve().parents[1] / "app"
PACKAGE = "app.services.documents"
SUBMODULES = {
    path.stem for path in (APP / "services" / "documents").glob("*.py") if path.stem != "__init__"
}

ENTRY_POINTS = {f"{PACKAGE}.worker", f"{PACKAGE}.ordering"}


def _forbidden(name: str | None) -> str | None:
    if not name:
        return None
    return next((banned for banned in FORBIDDEN if name == banned or name.startswith(f"{banned}.")), None)


def _imports_outside_the_package():
    package = APP / "services" / "documents"
    for path in APP.rglob("*.py"):
        if package in path.parents:
            continue
        relative = path.relative_to(APP.parent).as_posix()
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom):
                yield relative, node.module
                if node.module == PACKAGE:
                    for alias in node.names:
                        if alias.name in SUBMODULES:
                            yield relative, f"{PACKAGE}.{alias.name}"
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    yield relative, alias.name


def test_no_module_outside_the_package_opens_a_document_itself():
    offenders = [
        f"{relative}: {name}"
        for relative, name in _imports_outside_the_package()
        if _forbidden(name) and (relative, _forbidden(name)) not in ALLOWED_OUTSIDE
    ]

    assert offenders == []


def test_no_module_outside_the_package_reaches_a_parser_around_the_ceiling():
    offenders = [
        f"{relative}: {name}"
        for relative, name in _imports_outside_the_package()
        if name and name.startswith(f"{PACKAGE}.") and name not in ENTRY_POINTS
    ]

    assert offenders == []


def _reaches_into_the_package(module: str) -> set[str]:
    source = (APP / "services" / "documents" / f"{module}.py").read_text(encoding="utf-8")
    return {
        node.module
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.ImportFrom) and (node.module or "").startswith(PACKAGE)
    }


def test_the_worker_asks_the_front_door_rather_than_a_parser():
    source = (APP / "services" / "documents" / "worker.py").read_text(encoding="utf-8")

    assert _reaches_into_the_package("worker") == set()
    assert "documents.extract" in source and "documents.rebuild" in source


def test_taking_the_order_asks_the_front_door_rather_than_the_table_of_parsers():
    source = (APP / "services" / "documents" / "ordering.py").read_text(encoding="utf-8")

    assert _reaches_into_the_package("ordering") == set()
    assert "documents.refuse_if_untranslatable" in source


def test_every_parser_the_table_names_is_reachable():
    for content_type in limits.TRANSLATABLE:
        assert documents.output_format(content_type)


def test_a_word_document_goes_in_and_comes_back():
    body = f'<w:document xmlns:w="{W}"><w:body><w:p><w:r><w:t>Привіт</w:t></w:r></w:p></w:body></w:document>'
    data = docx_holding(body)

    document = documents.extract(DOCX, data)
    result = documents.rebuild(DOCX, data, {document.units[0].id: "Hello"})

    assert [u.text for u in documents.extract(DOCX, result).units] == ["Hello"]


def test_a_pdf_goes_in_and_a_word_document_comes_back():
    data = pdf_with(["The parties agreed"])

    document = documents.extract("application/pdf", data)
    result = documents.rebuild("application/pdf", data, {document.units[0].id: "Сторони"})

    assert documents.output_format("application/pdf").content_type == DOCX
    assert [u.text for u in documents.extract(DOCX, result).units] == ["Сторони"]


def test_a_csv_goes_in_and_a_csv_comes_back():
    data = "Найменування;Ціна\nОлівець;12".encode()

    document = documents.extract("text/csv", data)
    result = documents.rebuild("text/csv", data, {document.units[0].id: "Item"})

    assert result.decode().splitlines()[0] == "Item;Ціна"
    assert documents.output_format("text/csv").extension == ".csv"


def test_a_plain_text_file_goes_in_and_a_plain_text_file_comes_back():
    data = "Перший\nДругий".encode()

    document = documents.extract("text/plain", data)
    result = documents.rebuild("text/plain", data, {document.units[0].id: "First"})

    assert result.decode() == "First\nДругий"


def test_a_spreadsheet_keeps_its_own_shape():
    assert documents.output_format(XLSX) == (XLSX, ".xlsx")


def test_a_type_nobody_can_translate_is_refused_at_the_door():
    with pytest.raises(UnsupportedFileError):
        documents.extract("image/jpeg", b"whatever")


def test_the_ceiling_is_checked_once_here_rather_than_in_five_parsers():
    long_line = "слово " * (limits.MAX_CHARACTERS // 6 + 1)

    with pytest.raises(DocumentTooLargeError):
        documents.extract("text/plain", long_line.encode())


def test_a_word_document_survives_a_translation_holding_half_a_character():
    body = f'<w:document xmlns:w="{W}"><w:body><w:p><w:r><w:t>Привіт</w:t></w:r></w:p></w:body></w:document>'
    data = docx_holding(body)
    unit_id = documents.extract(DOCX, data).units[0].id

    result = documents.rebuild(DOCX, data, {unit_id: "Hello\ud800 there"})

    assert [u.text for u in documents.extract(DOCX, result).units] == ["Hello there"]


def test_a_pdf_survives_a_translation_holding_half_a_character():
    data = pdf_with(["The parties agreed"])
    unit_id = documents.extract("application/pdf", data).units[0].id

    result = documents.rebuild("application/pdf", data, {unit_id: "Сторони\ud800"})

    assert [u.text for u in documents.extract(DOCX, result).units] == ["Сторони"]


def test_a_csv_survives_a_translation_holding_half_a_character():
    data = "Найменування;Ціна\n".encode()
    unit_id = documents.extract("text/csv", data).units[0].id

    result = documents.rebuild("text/csv", data, {unit_id: "Item\ud800"})

    assert result.decode().startswith("Item;Ціна")


def test_a_plain_text_file_survives_a_translation_holding_half_a_character():
    data = "Перший".encode()
    unit_id = documents.extract("text/plain", data).units[0].id

    result = documents.rebuild("text/plain", data, {unit_id: "First\ud800"})

    assert result.decode() == "First"


def test_a_control_character_never_reaches_the_document():
    body = f'<w:document xmlns:w="{W}"><w:body><w:p><w:r><w:t>Привіт</w:t></w:r></w:p></w:body></w:document>'
    data = docx_holding(body)
    unit_id = documents.extract(DOCX, data).units[0].id

    result = documents.rebuild(DOCX, data, {unit_id: "Ціна\x00 12"})

    assert [u.text for u in documents.extract(DOCX, result).units] == ["Ціна 12"]


def test_a_document_at_the_ceiling_still_goes_through():
    data = ("слово\n" * 10).encode()

    assert documents.extract("text/plain", data).unit_count == 10

