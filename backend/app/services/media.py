"""What the bytes actually are, and what is left of them after we strip metadata.

Nothing here touches the database or knows what an attachment is; it works on a
`bytes` and hands back a `bytes`. That is also where Pillow lives, so the rest of
the service never imports it.
"""

import asyncio
import zipfile
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO

from PIL import Image, UnidentifiedImageError

from app.core.errors import UnsupportedFileError

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

TEXT_TYPES = frozenset({"text/plain", "text/csv"})

TEXT = "text"

MP4_AUDIO = "audio/mp4"
WEBM_AUDIO = "audio/webm"

_MP4_RECORDING_BRANDS = frozenset(
    {b"M4A ", b"isom", b"iso2", b"iso3", b"iso4", b"iso5", b"iso6", b"mp41", b"mp42", b"dash"}
)
_EBML_MAGIC = b"\x1a\x45\xdf\xa3"
_EBML_DOCTYPE_WINDOW = 64
_WEBM_VIDEO_CODECS = (b"V_VP8", b"V_VP9", b"V_AV1", b"V_MPEG4")
_MP4_BOXES_PER_LEVEL = (64, 16, 16, 16)

_TEXT_CONTROLS = frozenset({0x09, 0x0A, 0x0D, 0x0C})
_MAX_STRAY_CONTROLS = 0.05
_SNIFF_BYTES = 1 << 20

MAX_EDGE = 2048

DECODE_CEILING: dict[str, int] = {
    "image/jpeg": 100_000_000,
    "image/png": 12_000_000,
    "image/webp": 12_000_000,
}

MAX_ZIP_DIRECTORY_BYTES = 1024 * 1024
"""The largest list of contents we will read to find out what an archive is.

Telling a `.docx` from an `.xlsx` means reading the names of the entries, and that
is not free the way it looks: `zipfile` builds an object for every entry in the
list before answering anything, synchronously, in the request. Measured: a 25.8 MB
upload holding 301 590 empty entries held the event loop for 1.4 s and grew the
process by 172 MB — before `MAX_ZIP_ENTRIES` had a chance to count them, because
that limit is checked when a document is translated, not when it is uploaded. A
hand-built archive with no local headers fits twice as many into the same size.

Bounded by the list's size in bytes, which the last few bytes of the archive state
and which `zipfile` itself obeys: it reads exactly that much and walks it. The
number of entries is stated there too, and is not used — `zipfile` ignores it, so
an archive that claims one entry and lists a million would pass a check on it.

A megabyte is room for about nine thousand entries with ordinary Office names — a
real spreadsheet with charts, pivots and pictures has hundreds — and bounds what a
crafted list can make us build to a few megabytes and milliseconds.
"""


def zip_directory_bytes(data: bytes) -> int | None:
    """How big the archive says its list of contents is, read from its last bytes only.

    None when there is no readable end record, which means it is not an archive.
    """
    try:
        end = zipfile._EndRecData(BytesIO(data))
    except OSError:
        return None
    return None if end is None else end[zipfile._ECD_SIZE]


_DECODERS = ThreadPoolExecutor(max_workers=2, thread_name_prefix="verba-image")

_SAVE_AS: dict[str, tuple[str, dict]] = {
    "image/jpeg": ("JPEG", {"quality": 88, "optimize": True, "comment": b""}),
    "image/png": ("PNG", {"optimize": True}),
    "image/webp": ("WEBP", {"quality": 88}),
}


def _zip_contents(data: bytes) -> str | None:
    """Which Office format a zip actually is, by what is inside it.

    docx and xlsx are both zip files, so the signature alone cannot tell them apart —
    or tell either of them from a plain archive of anything at all. Reading the
    entry names costs nothing (the central directory is not compressed data) and
    turns "it is a zip" into "it is a Word document".
    """
    directory = zip_directory_bytes(data)
    if directory is None or directory > MAX_ZIP_DIRECTORY_BYTES:
        return None
    try:
        with zipfile.ZipFile(BytesIO(data)) as archive:
            names = archive.namelist()
    except (zipfile.BadZipFile, OSError):
        return None
    if any(name.startswith("word/") for name in names):
        return DOCX
    if any(name.startswith("xl/") for name in names):
        return XLSX
    return None


def _is_text(data: bytes) -> bool:
    """Text, without insisting on which encoding.

    This used to require valid UTF-8, and that refused the most ordinary file in a
    Ukrainian office: a CSV exported from Excel on Windows, which is cp1251. It also
    refused latin-1 and anything else single-byte. Measured before the change —
    `sniff` on a cp1251 CSV answered None, and the upload came back "that file is not
    what it says it is".

    What is left is what actually separates text from a binary: no NUL bytes, and
    almost no control characters other than the ones text really contains. Random
    binary runs about 11% control bytes; prose and CSV run near zero.

    UTF-16 is still refused, because it is full of NULs and dropping that check would
    let most binaries through. Excel calls it "Unicode text" and it is a deliberate
    choice nobody makes for a CSV by accident.

    Only the first megabyte is looked at. This runs on the event loop, and decoding
    twenty megabytes to answer a yes/no question held it for 15 ms.
    """
    sample = data[:_SNIFF_BYTES]
    if not sample or b"\x00" in sample:
        return False
    stray = sum(1 for byte in sample if byte < 0x20 and byte not in _TEXT_CONTROLS)
    return stray / len(sample) <= _MAX_STRAY_CONTROLS


class _TooManyBoxes(Exception):
    """A level held more boxes than any recording has, with more still to read."""


def _mp4_boxes(data: bytes, start: int, end: int, limit: int):
    """`(type, payload_start, payload_end)` of the boxes lying between two offsets.

    Stops at the first thing that makes no sense — a box too small to hold its own
    header, a header cut off by the end. At `limit` boxes with more still to come it
    raises `_TooManyBoxes`, which the caller reads as "cannot be shown to be audio": a
    quiet stop there let a film pass by hiding its picture track behind padding. A box claiming more than is left is
    walked as far as it goes: a file cut short is not for this to judge.
    """
    position = start
    for _ in range(limit + 1):
        if position + 8 > end:
            return
        if _ == limit:
            raise _TooManyBoxes
        size = int.from_bytes(data[position : position + 4], "big")
        kind = data[position + 4 : position + 8]
        header = 8
        if size == 1:
            if position + 16 > end:
                return
            size = int.from_bytes(data[position + 8 : position + 16], "big")
            header = 16
        elif size == 0:
            size = end - position
        if size < header:
            return
        yield kind, position + header, min(position + size, end)
        position += size


def _mp4_has_picture(data: bytes) -> bool:
    """Whether any track of the file is a picture: `moov` > `trak` > `mdia` > `hdlr`
    names what each track is, and `vide` is video."""
    try:
        return _has_video_track(data)
    except _TooManyBoxes:
        return True


def _has_video_track(data: bytes) -> bool:
    top, per_track, per_media, per_handler = _MP4_BOXES_PER_LEVEL
    for kind, start, end in _mp4_boxes(data, 0, len(data), top):
        if kind != b"moov":
            continue
        for track, track_start, track_end in _mp4_boxes(data, start, end, per_track):
            if track != b"trak":
                continue
            for media_box, media_start, media_end in _mp4_boxes(
                data, track_start, track_end, per_media
            ):
                if media_box != b"mdia":
                    continue
                for handler, handler_start, _ in _mp4_boxes(
                    data, media_start, media_end, per_handler
                ):
                    if handler == b"hdlr" and data[handler_start + 8 : handler_start + 12] == b"vide":
                        return True
    return False


def _recording_container(data: bytes) -> str | None:
    """Which recording container this is, by its first bytes — or None.

    An MP4 is a `ftyp` box whose major brand names what it is for, and brands are
    the only thing that keeps a HEIC photo (`heic`, `mif1`) or a QuickTime movie
    (`qt  `) from passing as a voice recording: they share the container and
    nothing else. An allow-list of the brands phones and browsers write for audio,
    not a list of the ones to refuse.

    A film shares the brands too (`isom`, `mp42`), so the tracks are read as well: one
    that is a picture makes it a video, not a recording. A file whose track list
    cannot be found or read is let through — it would fail to play, and refusing what
    cannot be read would refuse files that are only cut short.

    WebM is the same EBML container as Matroska; the document type inside, near
    the start, says which, and a codec name anywhere in the file says whether there is a
    picture (padding can push the track list as far from the start as the sender likes).
    """
    if data[4:8] == b"ftyp" and data[8:12] in _MP4_RECORDING_BRANDS:
        return None if _mp4_has_picture(data) else MP4_AUDIO
    if data.startswith(_EBML_MAGIC) and b"webm" in data[:_EBML_DOCTYPE_WINDOW]:
        return None if any(codec in data for codec in _WEBM_VIDEO_CODECS) else WEBM_AUDIO
    return None


def sniff(data: bytes) -> str | None:
    """The type the bytes say they are, ignoring what anybody claimed."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    if data.startswith(b"PK\x03\x04"):
        return _zip_contents(data)
    recording = _recording_container(data)
    if recording is not None:
        return recording
    if _is_text(data):
        return TEXT
    return None


def verify(declared: str, data: bytes) -> None:
    """Refuse a file whose contents disagree with its stated type.

    Without this the allow-list is decoration: `Content-Type: application/pdf` on an
    executable passes every check and lands in the bucket, to be handed back later
    with that same content type on it.
    """
    actual = sniff(data)
    if actual == TEXT and declared in TEXT_TYPES:
        return
    if actual != declared:
        raise UnsupportedFileError("that file is not what it says it is")


def _restrip(data: bytes, content_type: str) -> tuple[bytes, int, int]:
    try:
        image = Image.open(BytesIO(data))
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError):
        raise UnsupportedFileError("that image could not be read") from None

    with image:
        if image.size[0] * image.size[1] > DECODE_CEILING[content_type]:
            raise UnsupportedFileError("that image is too large to open")
        target, options = _SAVE_AS[content_type]

        image.draft(None, (MAX_EDGE, MAX_EDGE))

        prepared = (
            image.convert("RGB")
            if target == "JPEG" and image.mode not in ("RGB", "L")
            else image
        )
        try:
            if max(prepared.size) > MAX_EDGE:
                prepared.thumbnail((MAX_EDGE, MAX_EDGE))
            buffer = BytesIO()
            prepared.save(buffer, format=target, **options)
        except (OSError, ValueError):
            raise UnsupportedFileError("that image could not be read") from None
        width, height = prepared.size
    return buffer.getvalue(), width, height


async def strip_metadata(data: bytes, content_type: str) -> tuple[bytes, int, int]:
    """Re-encode an image, and return it with its dimensions.

    Decoding and re-encoding drops everything that is not pixels — which is the
    point. A photo from a phone carries the model, the timestamp and, unless the
    owner turned it off, the coordinates of wherever it was taken. Compressing on the
    client removes those too, but only for a photo chosen through the photo picker:
    the same file chosen through the file picker arrives untouched. A promise that
    depends on which button was pressed is not a promise.

    In a thread because it is the one genuinely CPU-bound thing in the request path,
    and the event loop belongs to everybody else's socket. In a thread pool of two
    rather than `asyncio.to_thread`, because the default executor would let eight
    decodes run at once and the memory this holds is per-decode.
    """
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(_DECODERS, _restrip, data, content_type)
