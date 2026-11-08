"""Opening an archive somebody else made.

Until now a zip was only ever *looked at* — `media._zip_contents` reads the list of
names to tell a `.docx` from an `.xlsx`, and reading names costs nothing. Unpacking
is a different thing entirely: the file decides how much memory we spend, and a
one-megabyte archive that unpacks to eight gigabytes is a standard exercise, not a
hypothesis.

Two checks, and they are not the same check twice. The central directory says how
big each entry claims to be, and reading that is free — it is what lets a bomb be
refused before a byte of it is decompressed. But the claim is written by whoever
built the archive and can simply be false, so every entry is also read through a
ceiling: the stream is allowed to produce what it promised and not a byte more.
"""

import copy
import re
import zipfile
from io import BytesIO

from app.core.errors import DocumentTooLargeError, DocumentUnreadableError
from app.services import media
from app.services.documents.limits import MAX_UNCOMPRESSED_BYTES, MAX_ZIP_ENTRIES


def _is_unsafe(name: str) -> bool:
    """A name that escapes the archive it is in.

    Nothing here writes to a disk, so this is not protecting us. It is about what we
    put our name on: the rebuilt file is handed to a colleague, and a document whose
    entries are called `../../autostart.desktop` is not a document we should be the
    ones to send. Refused rather than dropped, because an archive built that way is
    not a document with a flaw, it is not a document.
    """
    return (
        name.startswith("/")
        or name.startswith("\\")
        or ".." in name.replace("\\", "/").split("/")
        or (len(name) > 1 and name[1] == ":")
    )


def archive(data: bytes) -> zipfile.ZipFile:
    """An open archive, having refused what the central directory already gives away.

    The size of that directory is checked before it is read, for the reason at
    `media.MAX_ZIP_DIRECTORY_BYTES`: counting the entries means building every one of
    them first. A file uploaded before that check existed can still reach here.
    """
    directory = media.zip_directory_bytes(data)
    if directory is None:
        raise DocumentUnreadableError("that file is not an archive we can open")
    if directory > media.MAX_ZIP_DIRECTORY_BYTES:
        raise DocumentTooLargeError("that document has too many parts")
    try:
        opened = zipfile.ZipFile(BytesIO(data))
        entries = opened.infolist()
    except (zipfile.BadZipFile, OSError) as broken:
        raise DocumentUnreadableError("that file is not an archive we can open") from broken

    if len(entries) > MAX_ZIP_ENTRIES:
        raise DocumentTooLargeError("that document has too many parts")
    if sum(entry.file_size for entry in entries) > MAX_UNCOMPRESSED_BYTES:
        raise DocumentTooLargeError("that document unpacks to too much")
    if any(_is_unsafe(entry.filename) for entry in entries):
        raise DocumentUnreadableError("that archive has entries outside itself")
    return opened


def read(opened: zipfile.ZipFile, name: str, limit: int = MAX_UNCOMPRESSED_BYTES) -> bytes:
    """One entry, decompressed no further than `limit`.

    The second line, not the first. Measured: `zipfile` bounds the stream it hands
    out by the size the central directory declared and then fails the CRC, so an
    archive that understates itself is refused as corrupt and one that overstates
    itself never gets here — `archive` above already turned it away. That makes this
    ceiling unreachable through `zipfile` as it behaves today, which is exactly why
    it is written down rather than assumed: the guarantee we depend on should be one
    we state, not one a standard library happens to provide this year.
    """
    try:
        with opened.open(name) as stream:
            body = stream.read(limit + 1)
    except (zipfile.BadZipFile, KeyError, OSError, RuntimeError, EOFError) as broken:
        raise DocumentUnreadableError("a part of that document could not be read") from broken
    if len(body) > limit:
        raise DocumentTooLargeError("a part of that document unpacks to too much")
    return body


_CHUNK = 1024 * 1024
_OVERLAP = 256
_READ_ERRORS = (zipfile.BadZipFile, KeyError, OSError, RuntimeError, EOFError)


def _chunks(opened: zipfile.ZipFile, name: str):
    """One entry, a megabyte at a time, never assembled."""
    try:
        with opened.open(name) as stream:
            while chunk := stream.read(_CHUNK):
                yield chunk
    except _READ_ERRORS as broken:
        raise DocumentUnreadableError("a part of that document could not be read") from broken


def contains(opened: zipfile.ZipFile, name: str, pattern: re.Pattern[bytes]) -> bool:
    """Whether a pattern appears in an entry, found without holding the entry whole.

    For deciding whether a part needs parsing at all. The last few hundred bytes of
    each chunk are carried into the next, so a match that straddles two chunks is
    still found — as long as it is shorter than that, which every tag we look for is.
    """
    tail = b""
    for chunk in _chunks(opened, name):
        window = tail + chunk
        if pattern.search(window):
            return True
        tail = window[-_OVERLAP:]
    return False


def copy_into(
    opened: zipfile.ZipFile, target: zipfile.ZipFile, replacements: dict[str, bytes]
) -> None:
    """Every entry into `target`, replaced where asked and streamed where not.

    Under one budget shared between them, for the reason `read` has one: a ceiling per
    entry would let a thousand entries each spend all of it. Streamed rather than read,
    because an untouched part is by far the largest thing in most archives — the sheet
    of numbers beside the few words being translated — and holding it whole to write it
    straight back out took 170 MB for a 77 MB sheet.

    Each entry's `ZipInfo` is copied rather than reused, so timestamps and compression
    survive — and copied rather than passed straight in, because writing an entry
    rewrites its `ZipInfo` in place (where it now sits in the new archive), and the
    source archive finds its own entries through those very objects. Passed in whole,
    the first entry happened to survive, being at offset 0 in both files, and every
    entry after it was read from the wrong place.
    """
    budget = MAX_UNCOMPRESSED_BYTES
    for entry in opened.infolist():
        replacement = replacements.get(entry.filename)
        if replacement is not None:
            target.writestr(copy.copy(entry), replacement)
            continue
        with target.open(copy.copy(entry), "w") as sink:
            for chunk in _chunks(opened, entry.filename):
                budget -= len(chunk)
                if budget < 0:
                    raise DocumentTooLargeError("that document unpacks to too much")
                sink.write(chunk)
