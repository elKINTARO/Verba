import uuid
import zipfile
import zlib
from fractions import Fraction
from io import BytesIO
from urllib.parse import quote

import pytest
from PIL import Image
from sqlalchemy import select

from app.core.config import settings
from app.core.errors import UnsupportedFileError
from app.models import Attachment
from app.services import attachments as attachments_service
from app.services import media
from app.services.storage.factory import object_store

from conftest import signup

CAMERA = "SECRET-CAMERA-MAKE"


def photo_with_gps(size=(60, 40)) -> bytes:
    exif = Image.Exif()
    exif[0x010F] = CAMERA
    gps = exif.get_ifd(0x8825)
    gps[1] = "N"
    gps[2] = (Fraction(50), Fraction(27), Fraction(0))
    gps[3] = "E"
    gps[4] = (Fraction(30), Fraction(31), Fraction(0))
    buffer = BytesIO()
    Image.new("RGB", size, (10, 120, 200)).save(buffer, format="JPEG", exif=exif.tobytes())
    return buffer.getvalue()


def plain_image(fmt="PNG", size=(24, 16)) -> bytes:
    buffer = BytesIO()
    Image.new("RGB", size, (200, 30, 30)).save(buffer, format=fmt)
    return buffer.getvalue()


def office_zip(prefix: str) -> bytes:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr(f"{prefix}/document.xml", "<w:document/>")
    return buffer.getvalue()


async def _upload(client, headers, body, content_type, file_name="thing"):
    return await client.post(
        "/api/attachments",
        content=body,
        headers={**headers, "content-type": content_type, "x-file-name": quote(file_name)},
    )


async def _stored_bytes(session, attachment_id: str) -> bytes:
    attachment = await session.scalar(
        select(Attachment).where(Attachment.id == uuid.UUID(attachment_id))
    )
    return object_store().objects[attachment.storage_key][0]


async def test_a_photo_loses_the_place_it_was_taken(client, session):
    original = photo_with_gps()
    assert CAMERA.encode() in original, "the fixture must carry what we claim to strip"
    _, headers = await signup(client)

    response = await _upload(client, headers, original, "image/jpeg", "holiday.jpg")

    stored = await _stored_bytes(session, response.json()["id"])
    assert CAMERA.encode() not in stored
    assert dict(Image.open(BytesIO(stored)).getexif()) == {}


async def test_the_picture_itself_survives(client, session):
    _, headers = await signup(client)

    response = await _upload(client, headers, photo_with_gps((60, 40)), "image/jpeg")

    stored = await _stored_bytes(session, response.json()["id"])
    image = Image.open(BytesIO(stored))
    assert image.size == (60, 40)
    assert image.format == "JPEG"


async def test_dimensions_are_recorded(client):
    _, headers = await signup(client)

    body = await _upload(client, headers, photo_with_gps((123, 45)), "image/jpeg")

    assert body.json()["width"] == 123
    assert body.json()["height"] == 45


async def test_a_document_has_no_dimensions(client):
    _, headers = await signup(client)

    response = await _upload(client, headers, b"%PDF-1.4 hello", "application/pdf", "a.pdf")

    assert response.json()["width"] is None
    assert response.json()["height"] is None


async def test_an_executable_wearing_a_pdf_label_is_refused(client):
    _, headers = await signup(client)

    response = await _upload(client, headers, b"MZ\x90\x00this is a windows binary",
                             "application/pdf", "invoice.pdf")

    assert response.status_code == 415


async def test_a_png_declared_as_a_jpeg_is_refused(client):
    _, headers = await signup(client)

    response = await _upload(client, headers, plain_image("PNG"), "image/jpeg")

    assert response.status_code == 415


async def test_a_real_pdf_passes(client):
    _, headers = await signup(client)

    response = await _upload(client, headers, b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n", "application/pdf")

    assert response.status_code == 201


@pytest.mark.parametrize("declared", ["text/plain", "text/csv"])
async def test_text_is_accepted_as_either_of_its_two_types(client, declared):
    _, headers = await signup(client)

    response = await _upload(client, headers, "рядок,ще один\n".encode(), declared)

    assert response.status_code == 201


async def test_a_binary_file_calling_itself_text_is_refused(client):
    _, headers = await signup(client)

    response = await _upload(client, headers, b"\x00\x01\x02\x03", "text/plain")

    assert response.status_code == 415


async def test_a_plain_archive_cannot_pass_as_a_word_document(client):
    _, headers = await signup(client)
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("holiday-photos/1.jpg", "not a document")

    response = await _upload(client, headers, buffer.getvalue(), media.DOCX, "report.docx")

    assert response.status_code == 415


async def test_a_real_word_document_passes(client):
    _, headers = await signup(client)

    response = await _upload(client, headers, office_zip("word"), media.DOCX, "report.docx")

    assert response.status_code == 201


async def test_a_spreadsheet_is_not_a_word_document(client):
    _, headers = await signup(client)

    response = await _upload(client, headers, office_zip("xl"), media.DOCX, "report.docx")

    assert response.status_code == 415


def mp4_with_brand(brand: bytes) -> bytes:
    return b"\x00\x00\x00\x18ftyp" + brand + b"\x00\x00\x02\x00" + brand + b"mp42" + b"\x00" * 64


def webm_header(doc_type: bytes = b"webm") -> bytes:
    return b"\x1a\x45\xdf\xa3\xa3\x42\x82" + bytes([len(doc_type)]) + doc_type + b"\x00" * 64


@pytest.mark.parametrize(
    "brand", [b"M4A ", b"isom", b"iso2", b"iso5", b"iso6", b"mp41", b"mp42", b"dash"]
)
def test_an_mp4_container_of_a_recording_is_recognised(brand):
    assert media.sniff(mp4_with_brand(brand)) == media.MP4_AUDIO


@pytest.mark.parametrize("brand", [b"heic", b"heix", b"mif1", b"avif", b"qt  ", b"3gp4"])
def test_other_things_that_share_the_container_are_not_taken_for_a_recording(brand):
    assert media.sniff(mp4_with_brand(brand)) != media.MP4_AUDIO


def test_a_webm_recording_is_recognised():
    assert media.sniff(webm_header()) == media.WEBM_AUDIO


def test_a_matroska_file_is_not_taken_for_webm():
    assert media.sniff(webm_header(b"matroska")) != media.WEBM_AUDIO


@pytest.mark.parametrize("cut", [0, 3, 7, 11])
def test_a_truncated_header_is_refused_not_a_crash(cut):
    assert media.sniff(mp4_with_brand(b"M4A ")[:cut]) != media.MP4_AUDIO
    assert media.sniff(webm_header()[:cut]) != media.WEBM_AUDIO


def mp4_box(kind: bytes, payload: bytes = b"") -> bytes:
    return (8 + len(payload)).to_bytes(4, "big") + kind + payload


def mp4_track(handler: bytes) -> bytes:
    hdlr = b"\x00" * 8 + handler + b"\x00" * 13
    return mp4_box(b"trak", mp4_box(b"mdia", mp4_box(b"hdlr", hdlr)))


def mp4_with_tracks(*handlers: bytes, moov_last: bool = False, wide_mdat: bool = False) -> bytes:
    ftyp = mp4_box(b"ftyp", b"M4A \x00\x00\x02\x00M4A mp42")
    moov = mp4_box(b"moov", b"".join(mp4_track(handler) for handler in handlers))
    mdat = (
        b"\x00\x00\x00\x01mdat" + (16 + 256).to_bytes(8, "big") + b"\x00" * 256
        if wide_mdat
        else mp4_box(b"mdat", b"\x00" * 256)
    )
    return ftyp + (mdat + moov if moov_last else moov + mdat)


@pytest.mark.parametrize("moov_last", [False, True])
def test_an_mp4_that_holds_only_sound_is_a_recording(moov_last):
    assert media.sniff(mp4_with_tracks(b"soun", moov_last=moov_last)) == media.MP4_AUDIO


@pytest.mark.parametrize("moov_last", [False, True])
@pytest.mark.parametrize("handlers", [(b"vide",), (b"soun", b"vide"), (b"vide", b"soun")])
def test_an_mp4_with_a_picture_track_is_not_a_recording(handlers, moov_last):
    assert media.sniff(mp4_with_tracks(*handlers, moov_last=moov_last)) != media.MP4_AUDIO


def test_a_picture_track_is_found_behind_a_media_box_with_a_64_bit_size():
    assert media.sniff(mp4_with_tracks(b"vide", moov_last=True, wide_mdat=True)) != media.MP4_AUDIO


def test_a_video_is_refused_when_it_is_uploaded_as_a_recording():
    with pytest.raises(UnsupportedFileError):
        media.verify(media.MP4_AUDIO, mp4_with_tracks(b"soun", b"vide"))


def test_boxes_that_make_no_sense_end_the_search_instead_of_looping():
    ftyp = mp4_box(b"ftyp", b"M4A \x00\x00\x02\x00M4A mp42")
    nonsense = b"\x00\x00\x00\x03moov" + b"\xff" * 64
    huge = b"\xff\xff\xff\xffmoov" + b"\x00" * 64

    assert media.sniff(ftyp + nonsense) == media.MP4_AUDIO
    assert media.sniff(ftyp + huge) == media.MP4_AUDIO


def test_a_cut_off_file_is_given_the_benefit_of_the_doubt():
    cut = mp4_with_tracks(b"soun")[:60]

    assert media.sniff(cut) == media.MP4_AUDIO


def test_a_flood_of_empty_boxes_cannot_keep_the_search_busy():
    import time

    empties = mp4_box(b"free") * 200_000
    data = mp4_box(b"ftyp", b"M4A \x00\x00\x02\x00M4A mp42") + empties + mp4_box(b"moov")

    started = time.perf_counter()
    media.sniff(data)

    assert time.perf_counter() - started < 0.5


@pytest.mark.parametrize("codec", [b"V_VP8", b"V_VP9", b"V_AV1"])
def test_a_webm_with_a_video_codec_is_not_a_recording(codec):
    assert media.sniff(webm_header() + codec) != media.WEBM_AUDIO


def test_a_webm_that_names_only_an_audio_codec_is_one():
    assert media.sniff(webm_header() + b"A_OPUS") == media.WEBM_AUDIO


@pytest.mark.parametrize(
    ("declared", "data"),
    [
        (media.MP4_AUDIO, plain_image("PNG")),
        (media.MP4_AUDIO, b"MZ\x90\x00this is a windows binary"),
        (media.MP4_AUDIO, mp4_with_brand(b"heic")),
        (media.MP4_AUDIO, webm_header()),
        (media.WEBM_AUDIO, mp4_with_brand(b"M4A ")),
        ("image/jpeg", mp4_with_brand(b"M4A ")),
        ("application/pdf", webm_header()),
    ],
)
def test_a_recording_is_only_what_its_bytes_say(declared, data):
    with pytest.raises(UnsupportedFileError):
        media.verify(declared, data)


@pytest.mark.parametrize(
    ("declared", "data"),
    [(media.MP4_AUDIO, mp4_with_brand(b"M4A ")), (media.WEBM_AUDIO, webm_header())],
)
def test_a_recording_that_says_what_it_is_passes(declared, data):
    media.verify(declared, data)


def test_heic_is_not_on_the_accepted_list():
    assert "image/heic" not in attachments_service.ACCEPTED


def test_every_image_we_accept_can_be_opened_and_written_back():
    accepted = {t for t, (kind, _) in attachments_service.ACCEPTED.items() if kind == "image"}

    assert accepted == set(media.DECODE_CEILING)
    assert accepted == set(media._SAVE_AS)


@pytest.mark.parametrize("content_type", ["image/jpeg", "image/png", "image/webp"])
def test_every_ceiling_is_low_enough_to_ever_fire(content_type):
    assert media.DECODE_CEILING[content_type] < 179_000_000


def test_a_png_may_not_be_decoded_as_freely_as_a_jpeg():
    assert media.DECODE_CEILING["image/png"] < media.DECODE_CEILING["image/jpeg"]
    assert media.DECODE_CEILING["image/png"] <= 12_000_000


def test_a_jpeg_asks_the_decoder_for_a_smaller_bitmap(monkeypatch):
    asked = []
    opener = media.Image.open

    def spy(source, *args, **kwargs):
        image = opener(source, *args, **kwargs)
        original = image.draft
        image.draft = lambda mode, size: (asked.append(size), original(mode, size))[1]
        return image

    monkeypatch.setattr(media.Image, "open", spy)

    media._restrip(photo_with_gps((7000, 5000)), "image/jpeg")

    assert asked[0] == (media.MAX_EDGE, media.MAX_EDGE)


def test_a_converted_image_reports_the_size_it_was_stored_at():
    buffer = BytesIO()
    Image.new("CMYK", (5000, 4000), (0, 0, 0, 0)).save(buffer, format="JPEG")

    _, width, height = media._restrip(buffer.getvalue(), "image/jpeg")

    assert max(width, height) == media.MAX_EDGE


def test_only_two_images_are_decoded_at_once():
    assert media._DECODERS._max_workers == 2


async def test_a_huge_photo_is_stored_at_a_size_we_choose(client, session):
    _, headers = await signup(client)

    response = await _upload(client, headers, photo_with_gps((7000, 5000)), "image/jpeg")

    assert response.status_code == 201
    body = response.json()
    assert max(body["width"], body["height"]) == media.MAX_EDGE
    stored = await _stored_bytes(session, body["id"])
    assert max(Image.open(BytesIO(stored)).size) == media.MAX_EDGE


async def test_an_image_the_client_already_shrank_is_left_alone(client, session):
    _, headers = await signup(client)

    response = await _upload(client, headers, photo_with_gps((1600, 1200)), "image/jpeg")

    assert (response.json()["width"], response.json()["height"]) == (1600, 1200)


async def test_heic_is_refused_rather_than_stored_untouched(client):
    _, headers = await signup(client)

    response = await _upload(client, headers, b"\x00\x00\x00\x18ftypheic", "image/heic", "IMG.HEIC")

    assert response.status_code == 415


def _header_claiming(width: int, height: int) -> bytes:
    buffer = BytesIO()
    Image.new("L", (1, 1)).save(buffer, format="PNG")
    raw = bytearray(buffer.getvalue())
    raw[16:20] = width.to_bytes(4, "big")
    raw[20:24] = height.to_bytes(4, "big")
    raw[29:33] = zlib.crc32(bytes(raw[12:29])).to_bytes(4, "big")
    return bytes(raw)


def test_an_image_bigger_than_we_will_decode_is_refused(monkeypatch):
    monkeypatch.setitem(media.DECODE_CEILING, "image/png", 100)

    with pytest.raises(UnsupportedFileError, match="too large"):
        media._restrip(plain_image("PNG", (60, 40)), "image/png")


def test_pillows_own_bomb_guard_reaches_the_client_too():
    with pytest.raises(UnsupportedFileError):
        media._restrip(_header_claiming(30000, 30000), "image/png")


def test_a_broken_image_is_the_clients_problem_not_a_crash():
    with pytest.raises(UnsupportedFileError):
        media._restrip(b"\x89PNG\r\n\x1a\n" + b"rubbish from here on", "image/png")


async def test_uploads_are_rate_limited(client, monkeypatch):
    from app.api import deps

    monkeypatch.setattr(deps, "ATTACHMENT_MAX", 2)
    _, headers = await signup(client)

    codes = [
        (await _upload(client, headers, photo_with_gps(), "image/jpeg")).status_code
        for _ in range(3)
    ]

    assert codes[:2] == [201, 201]
    assert codes[2] == 429


@pytest.mark.parametrize(
    "encoding,label",
    [("cp1251", "Excel on a Ukrainian Windows"), ("utf-8", "anything modern")],
)
async def test_a_csv_exported_from_excel_is_accepted(client, encoding, label):
    _, headers = await signup(client)
    body = "Прізвище,Сума\nШевченко,1200\n".encode(encoding)

    response = await _upload(client, headers, body, "text/csv", "звіт.csv")

    assert response.status_code == 201, label


def test_utf16_is_still_refused_and_that_is_the_trade():
    assert media.sniff("Прізвище,Сума\n".encode("utf-16")) is None


def test_a_binary_without_nulls_is_still_not_text():
    noise = bytes(b for b in range(1, 256) if b != 0) * 40

    assert media.sniff(noise) is None


def test_only_the_first_megabyte_is_examined():
    assert media._SNIFF_BYTES == 1 << 20
    assert media.sniff(b"a" * (media._SNIFF_BYTES + 10) + b"\x00") == media.TEXT


async def test_an_image_that_grows_in_re_encoding_is_still_refused(client, monkeypatch):
    _, headers = await signup(client)
    photo = photo_with_gps((300, 200))
    monkeypatch.setattr(settings, "attachment_max_bytes", len(photo) + 1000)

    async def grow(data, content_type):
        return b"\xff\xd8\xff" + b"x" * 100_000, 300, 200

    monkeypatch.setattr(media, "strip_metadata", grow)

    response = await _upload(client, headers, photo, "image/jpeg")

    assert response.status_code == 413


MARK = b"VERBA-PLANTED-METADATA"


def _carrying_everything(content_type: str) -> tuple[bytes, list[bytes]]:
    from PIL import PngImagePlugin

    exif = Image.Exif()
    exif[0x010F] = (MARK + b"-exif").decode()
    buffer = BytesIO()
    image = Image.new("RGB", (32, 24), (40, 90, 160))
    if content_type == "image/jpeg":
        image.save(buffer, "JPEG", exif=exif.tobytes(), comment=MARK + b"-comment",
                   icc_profile=b"\0" * 128 + MARK + b"-icc", xmp=MARK + b"-xmp")
        planted = [b"-exif", b"-comment", b"-icc", b"-xmp"]
    elif content_type == "image/png":
        text = PngImagePlugin.PngInfo()
        text.add_text("Comment", (MARK + b"-text").decode())
        text.add_itxt("XML:com.adobe.xmp", (MARK + b"-itxt").decode())
        image.save(buffer, "PNG", pnginfo=text, exif=exif.tobytes())
        planted = [b"-exif", b"-text", b"-itxt"]
    else:
        image.save(buffer, "WEBP", exif=exif.tobytes(), xmp=MARK + b"-xmp",
                   icc_profile=b"\0" * 128 + MARK + b"-icc")
        planted = [b"-exif", b"-xmp", b"-icc"]
    return buffer.getvalue(), planted


@pytest.mark.parametrize("content_type", sorted(media.DECODE_CEILING))
async def test_no_kind_of_metadata_survives_being_re_encoded(content_type):
    original, planted = _carrying_everything(content_type)
    assert all(MARK + kind in original for kind in planted), "the fixture must carry it all"

    stored, _, _ = await media.strip_metadata(original, content_type)

    assert [kind for kind in planted if MARK + kind in stored] == []


def test_a_picture_track_hidden_behind_many_audio_tracks_is_not_a_recording():
    assert media.sniff(mp4_with_tracks(*([b"soun"] * 16), b"vide")) != media.MP4_AUDIO


def test_a_picture_track_hidden_behind_padding_boxes_is_not_a_recording():
    ftyp = mp4_box(b"ftyp", b"M4A \x00\x00\x02\x00M4A mp42")
    moov = mp4_box(b"moov", mp4_track(b"vide"))

    assert media.sniff(ftyp + mp4_box(b"free") * 70 + moov) != media.MP4_AUDIO


def test_a_webm_video_codec_far_from_the_start_is_still_found():
    padded = webm_header() + b"\xec\x40\x00" + b"\x00" * 6000 + b"V_VP9"

    assert media.sniff(padded) != media.WEBM_AUDIO


async def test_checking_an_upload_does_not_run_on_the_event_loop():
    import inspect

    from app.services import attachments

    assert "to_thread(media.verify" in inspect.getsource(attachments)
