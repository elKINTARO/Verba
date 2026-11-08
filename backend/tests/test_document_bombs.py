import re
import resource
import time
import tracemalloc
import zipfile
import zlib
from io import BytesIO

import pytest

from app.core.errors import DocumentTooLargeError, DocumentUnreadableError, UnsupportedFileError
from app.services import media
from app.services import documents
from app.services.documents import docx, limits, safe_zip, xlsx
from app.services.documents.limits import MAX_ZIP_ENTRIES
from app.services.media import DOCX, XLSX
from bombs import (
    crowded_directory,
    BILLION_LAUGHS,
    EXTERNAL_ENTITY,
    QUADRATIC_BLOWUP,
    docx_holding,
    escaping_entry,
    lying_zip,
    many_entries,
    zip_bomb,
)
from pdfs import pdf_with

BUDGET_SECONDS = 2.0
BUDGET_MB = 100


def peak_mb() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024 * 1024)


def refused_cheaply(call) -> Exception:
    before, started = peak_mb(), time.monotonic()
    with pytest.raises((DocumentTooLargeError, DocumentUnreadableError)) as refusal:
        call()
    assert time.monotonic() - started < BUDGET_SECONDS
    assert peak_mb() - before < BUDGET_MB
    return refusal.value


def test_a_zip_bomb_is_refused_without_unpacking_it():
    bomb = zip_bomb()

    refused_cheaply(lambda: docx.extract(bomb))


def test_a_zip_bomb_is_refused_by_what_it_claims_not_by_what_it_does():
    with pytest.raises(DocumentTooLargeError):
        safe_zip.archive(zip_bomb())


def test_an_entry_bigger_than_the_ceiling_it_is_read_under_is_refused():
    opened = safe_zip.archive(zip_bomb(unpacked_bytes=2 * 1024 * 1024))

    with pytest.raises(DocumentTooLargeError):
        safe_zip.read(opened, "word/document.xml", limit=1024)


def test_an_archive_that_lies_about_its_size_is_refused_rather_than_half_read():
    data = lying_zip(claimed_bytes=1024, real_bytes=8 * 1024 * 1024)

    opened = safe_zip.archive(data)

    with pytest.raises((DocumentTooLargeError, DocumentUnreadableError)):
        safe_zip.read(opened, "word/document.xml")


def test_too_many_entries_are_refused():
    with pytest.raises(DocumentTooLargeError):
        safe_zip.archive(many_entries(MAX_ZIP_ENTRIES + 1))


def test_an_ordinary_number_of_entries_is_fine():
    safe_zip.archive(many_entries(20))


def test_an_entry_pointing_outside_the_archive_is_refused():
    with pytest.raises(DocumentUnreadableError):
        safe_zip.archive(escaping_entry())


def test_an_absolute_entry_name_is_refused():
    with pytest.raises(DocumentUnreadableError):
        safe_zip.archive(escaping_entry("/etc/cron.d/payload"))


def test_a_windows_drive_letter_is_refused():
    with pytest.raises(DocumentUnreadableError):
        safe_zip.archive(escaping_entry("C:/windows/system32/payload"))


def test_an_ordinary_name_with_dots_in_it_is_allowed():
    safe_zip.archive(escaping_entry("word/media/my..photo.png"))


def test_the_billion_laughs_is_refused_quickly():
    refused_cheaply(lambda: docx.extract(docx_holding(BILLION_LAUGHS)))


def test_the_quadratic_blowup_is_refused_quickly():
    refused_cheaply(lambda: docx.extract(docx_holding(QUADRATIC_BLOWUP)))


def test_an_external_entity_is_refused_rather_than_fetched():
    refusal = refused_cheaply(lambda: docx.extract(docx_holding(EXTERNAL_ENTITY)))

    assert "passwd" not in str(refusal)
    assert "root:" not in str(refusal)


def test_a_document_type_declaration_is_refused_on_its_own():
    harmless = (
        '<?xml version="1.0"?><!DOCTYPE w:document>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body/></w:document>"
    )

    with pytest.raises(DocumentUnreadableError):
        docx.extract(docx_holding(harmless))


def test_the_refusal_does_not_depend_on_how_the_declaration_is_spelled():
    shouting = (
        '<?xml version="1.0"?><!doctype w:document>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body/></w:document>"
    )

    with pytest.raises(DocumentUnreadableError):
        docx.extract(docx_holding(shouting))


def test_an_ordinary_document_still_opens():
    ordinary = (
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body><w:p><w:r><w:t>Привіт</w:t></w:r></w:p></w:body></w:document>"
    )

    assert [u.text for u in docx.extract(docx_holding(ordinary)).units] == ["Привіт"]


def test_every_entry_comes_back_when_the_archive_is_ordinary():
    source = many_entries(3)
    target = BytesIO()
    with zipfile.ZipFile(target, "w") as rebuilt:
        safe_zip.copy_into(safe_zip.archive(source), rebuilt, {"word/media/image1.png": b"new"})

    copied = zipfile.ZipFile(BytesIO(target.getvalue()))
    original = zipfile.ZipFile(BytesIO(source))
    assert copied.namelist() == original.namelist()
    assert copied.read("word/media/image0.png") == original.read("word/media/image0.png")
    assert copied.read("word/media/image1.png") == b"new"


W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
S = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"


def held_mb(call) -> float:
    tracemalloc.start()
    try:
        with pytest.raises(DocumentTooLargeError):
            call()
        return tracemalloc.get_traced_memory()[1] / 1e6
    finally:
        tracemalloc.stop()


def word_file(**parts: str) -> bytes:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        for name, xml in parts.items():
            archive.writestr(name, xml)
    return buffer.getvalue()


def workbook(shared: str, sheet: str) -> bytes:
    return word_file(
        **{
            "xl/workbook.xml": "<workbook/>",
            "xl/sharedStrings.xml": f'<sst xmlns="{S}">{shared}</sst>',
            "xl/worksheets/sheet1.xml": f'<worksheet xmlns="{S}"><sheetData>{sheet}</sheetData></worksheet>',
        }
    )


def test_two_million_empty_paragraphs_are_refused_before_they_are_built():
    bomb = word_file(
        **{"word/document.xml": f'<w:document xmlns:w="{W}"><w:body>{"<w:p/>" * 2_000_000}</w:body></w:document>'}
    )

    assert held_mb(lambda: documents.extract(DOCX, bomb)) < 60


def test_four_megabytes_of_semicolons_are_refused_before_they_are_split():
    assert held_mb(lambda: documents.extract("text/csv", b";" * (4 * 1024 * 1024))) < 30


def test_two_million_short_lines_are_refused_before_they_are_split():
    assert held_mb(lambda: documents.extract("text/plain", b"a\n" * 2_000_000)) < 30


def test_a_text_file_of_blank_lines_is_refused_before_it_is_split(monkeypatch):
    monkeypatch.setattr(limits, "MAX_PIECES", 100)

    with pytest.raises(DocumentTooLargeError):
        documents.extract("text/plain", b"\n" * 101)


def test_a_windows_line_ending_is_one_line_and_not_two(monkeypatch):
    monkeypatch.setattr(limits, "MAX_PIECES", 100)

    assert documents.extract("text/plain", "рядок\r\n".encode() * 99).unit_count == 99


def test_an_xml_part_with_too_many_elements_is_refused(monkeypatch):
    monkeypatch.setattr(limits, "MAX_PIECES", 100)
    part = f'<w:document xmlns:w="{W}"><w:body>{"<w:p/>" * 101}</w:body></w:document>'

    with pytest.raises(DocumentTooLargeError):
        documents.extract(DOCX, word_file(**{"word/document.xml": part}))


def test_many_parts_each_under_the_limit_are_still_refused_together(monkeypatch):
    monkeypatch.setattr(limits, "MAX_PIECES", 100)
    footer = f'<w:ftr xmlns:w="{W}">{"<w:p/>" * 60}</w:ftr>'
    bomb = word_file(
        **{
            "word/document.xml": f'<w:document xmlns:w="{W}"><w:body/></w:document>',
            "word/footer1.xml": footer,
            "word/footer2.xml": footer,
        }
    )

    with pytest.raises(DocumentTooLargeError):
        documents.extract(DOCX, bomb)


def test_a_spreadsheet_of_numbers_is_not_refused_for_cells_nobody_would_translate(monkeypatch):
    monkeypatch.setattr(limits, "MAX_PIECES", 100)
    numbers = "".join(f'<row r="{r}"><c r="A{r}"><v>{r}</v></c></row>' for r in range(1, 200))
    data = workbook("<si><t>Назва</t></si>", numbers)

    document = documents.extract(XLSX, data)
    rebuilt = documents.rebuild(XLSX, data, {document.units[0].id: "Name"})

    assert [unit.text for unit in documents.extract(XLSX, rebuilt).units] == ["Name"]


def test_a_sheet_with_words_in_its_own_cells_is_still_read():
    inline = '<row r="1"><c r="A1" t="inlineStr"><is><t>Примітка</t></is></c></row>'

    assert [u.text for u in documents.extract(XLSX, workbook("", inline)).units] == ["Примітка"]


def test_a_pdf_with_too_many_objects_is_refused_before_it_is_opened(monkeypatch):
    monkeypatch.setattr(limits, "MAX_PDF_OBJECTS", 50)
    opened = []
    monkeypatch.setattr("app.services.documents.pdf.PdfReader", lambda *a: opened.append(a))

    with pytest.raises(DocumentTooLargeError):
        documents.extract("application/pdf", pdf_with(*[["page"]] * 30))
    assert opened == []


def test_a_pdf_that_understates_its_size_is_still_counted(monkeypatch):
    monkeypatch.setattr(limits, "MAX_PDF_OBJECTS", 50)
    honest = pdf_with(*[["page"]] * 30)
    lying = re.sub(rb"/Size \d+", b"/Size 3", honest)
    assert lying != honest

    with pytest.raises(DocumentTooLargeError):
        documents.extract("application/pdf", lying)


def test_sizing_up_a_pdf_takes_time_in_proportion_to_it_and_no_more():
    digits = b"%PDF-1.4\n" + b"1" * 40_000
    started = time.monotonic()

    with pytest.raises(DocumentUnreadableError):
        documents.extract("application/pdf", digits)

    assert time.monotonic() - started < 1


def test_a_file_attached_inside_a_pdf_is_measured_in_bytes_not_objects(monkeypatch):
    monkeypatch.setattr(limits, "MAX_PDF_OBJECTS", 100)
    attached = pdf_with(["The parties agree"]).replace(
        b"<< /Type /Catalog", b"<< /Params << /Size 1048576 >> /Type /Catalog"
    )

    assert documents.extract("application/pdf", attached).unit_count == 1


def one_page_drawing(instructions: bytes) -> bytes:
    compressed = zlib.compress(instructions, 9)
    bodies = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(compressed)
        + compressed
        + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for number, body in enumerate(bodies, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(bodies) + 1)
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (len(bodies) + 1, xref)
    return bytes(out)


def test_a_small_pdf_that_unpacks_into_seventy_megabytes_of_drawing_is_refused_quickly():
    bomb = one_page_drawing(b"BT /F1 12 Tf " + b"(a) Tj " * 10_000_000 + b"ET")
    assert len(bomb) < 200_000
    started = time.monotonic()

    assert held_mb(lambda: documents.extract("application/pdf", bomb)) < 60
    assert time.monotonic() - started < 2


def test_a_page_with_too_much_drawing_is_refused_before_it_is_laid_out(monkeypatch):
    monkeypatch.setattr(limits, "MAX_PDF_PAGE_CONTENT_BYTES", 1024)
    laid_out = []
    monkeypatch.setattr("pypdf.PageObject.extract_text", lambda *a, **k: laid_out.append(1) or "")

    with pytest.raises(DocumentTooLargeError):
        documents.extract("application/pdf", one_page_drawing(b"BT /F1 12 Tf " + b"(a) Tj " * 200 + b"ET"))
    assert laid_out == []


def test_many_pages_each_under_the_limit_are_still_refused_together(monkeypatch):
    monkeypatch.setattr(limits, "MAX_PDF_CONTENT_BYTES", 10_000)

    with pytest.raises(DocumentTooLargeError):
        documents.extract("application/pdf", pdf_with(*[["The parties agree"] * 20 for _ in range(30)]))


def test_an_ordinary_pdf_is_nowhere_near_the_object_limit():
    ordinary = pdf_with(*[["The parties agree"] * 20 for _ in range(300)])

    assert documents.extract("application/pdf", ordinary).unit_count == 300


def test_a_part_written_in_utf16_is_refused_before_the_parser_sees_it(monkeypatch):
    parsed = []
    monkeypatch.setattr(
        "app.services.documents.officexml.ElementTree.fromstring", lambda data: parsed.append(1)
    )
    utf16 = BILLION_LAUGHS if isinstance(BILLION_LAUGHS, bytes) else BILLION_LAUGHS.encode()
    utf16 = utf16.decode().replace('encoding="UTF-8"', 'encoding="UTF-16"').encode("utf-16")

    with pytest.raises(DocumentUnreadableError):
        docx.extract(docx_holding(utf16))
    assert parsed == []


def test_a_part_too_big_to_hold_is_refused_before_it_is_held(monkeypatch):
    monkeypatch.setattr("app.services.documents.docx.MAX_XML_PART_BYTES", 1024)
    part = f'<w:document xmlns:w="{W}"><w:body>{"<w:p><w:r><w:t>слово</w:t></w:r></w:p>" * 100}</w:body></w:document>'

    with pytest.raises(DocumentTooLargeError):
        documents.extract(DOCX, word_file(**{"word/document.xml": part}))


def test_a_large_sheet_of_numbers_is_never_held_whole():
    numbers = "".join(f'<row r="{r}"><c r="A{r}"><v>{r}</v></c></row>' for r in range(1, 300_000))
    data = workbook("<si><t>Назва</t></si>", numbers)
    tracemalloc.start()
    try:
        document = documents.extract(XLSX, data)
        rebuilt = documents.rebuild(XLSX, data, {document.units[0].id: "Name"})
        held = tracemalloc.get_traced_memory()[1] / 1e6
    finally:
        tracemalloc.stop()

    assert [unit.text for unit in documents.extract(XLSX, rebuilt).units] == ["Name"]
    assert held < len(numbers) / 1e6, f"held {held:.0f} MB for a {len(numbers) / 1e6:.0f} MB sheet"


def test_words_split_across_two_chunks_of_a_sheet_are_still_found(monkeypatch):
    monkeypatch.setattr(safe_zip, "_CHUNK", 64)
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("xl/worksheets/sheet1.xml", b"x" * 62 + b"<is><t>word</t></is>")

    opened = safe_zip.archive(buffer.getvalue())
    assert safe_zip.contains(opened, "xl/worksheets/sheet1.xml", xlsx._INLINE_STRING)


def test_copying_an_archive_shares_one_budget_between_its_entries(monkeypatch):
    source = safe_zip.archive(many_entries(3))
    monkeypatch.setattr(safe_zip, "MAX_UNCOMPRESSED_BYTES", 1)

    with pytest.raises(DocumentTooLargeError):
        with zipfile.ZipFile(BytesIO(), "w") as rebuilt:
            safe_zip.copy_into(source, rebuilt, {})


def _crowded_beyond_the_ceiling(claimed_entries=None) -> bytes:
    data = crowded_directory(30_000, claimed_entries)
    assert media.zip_directory_bytes(data) > media.MAX_ZIP_DIRECTORY_BYTES
    return data


def test_an_upload_listing_too_many_entries_is_turned_away_before_the_list_is_read():
    data = _crowded_beyond_the_ceiling()

    tracemalloc.start()
    started = time.monotonic()
    kind = media.sniff(data)
    elapsed = time.monotonic() - started
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    assert kind is None
    assert elapsed < 0.05
    assert peak < 1024 * 1024
    with pytest.raises(UnsupportedFileError):
        media.verify(DOCX, data)


def _never_open_it(monkeypatch):
    def opened(*args, **kwargs):
        raise AssertionError("the archive's list was read before its size was checked")

    monkeypatch.setattr(safe_zip.zipfile, "ZipFile", opened)


def test_the_worker_refuses_the_same_archive_before_reading_its_list(monkeypatch):
    data = _crowded_beyond_the_ceiling()
    _never_open_it(monkeypatch)

    with pytest.raises(DocumentTooLargeError):
        safe_zip.archive(data)


def test_an_archive_claiming_one_entry_while_listing_thousands_is_still_refused(monkeypatch):
    data = _crowded_beyond_the_ceiling(claimed_entries=1)

    assert media.sniff(data) is None
    _never_open_it(monkeypatch)
    with pytest.raises(DocumentTooLargeError):
        safe_zip.archive(data)


def test_an_office_file_with_hundreds_of_parts_still_uploads():
    assert media.sniff(many_entries(900)) == DOCX


def test_something_that_only_begins_like_an_archive_is_not_a_document():
    data = b"PK\x03\x04" + b"not really" * 100

    assert media.sniff(data) is None
    with pytest.raises(DocumentUnreadableError):
        safe_zip.archive(data)
