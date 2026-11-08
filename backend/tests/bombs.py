import zipfile
from io import BytesIO

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

BILLION_LAUGHS = f"""<?xml version="1.0"?>
<!DOCTYPE lolz [
 <!ENTITY lol "lol">
 <!ENTITY lol1 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">
 <!ENTITY lol2 "&lol1;&lol1;&lol1;&lol1;&lol1;&lol1;&lol1;&lol1;&lol1;&lol1;">
 <!ENTITY lol3 "&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;">
 <!ENTITY lol4 "&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;">
 <!ENTITY lol5 "&lol4;&lol4;&lol4;&lol4;&lol4;&lol4;&lol4;&lol4;&lol4;&lol4;">
 <!ENTITY lol6 "&lol5;&lol5;&lol5;&lol5;&lol5;&lol5;&lol5;&lol5;&lol5;&lol5;">
 <!ENTITY lol7 "&lol6;&lol6;&lol6;&lol6;&lol6;&lol6;&lol6;&lol6;&lol6;&lol6;">
 <!ENTITY lol8 "&lol7;&lol7;&lol7;&lol7;&lol7;&lol7;&lol7;&lol7;&lol7;&lol7;">
 <!ENTITY lol9 "&lol8;&lol8;&lol8;&lol8;&lol8;&lol8;&lol8;&lol8;&lol8;&lol8;">
]>
<w:document xmlns:w="{W}"><w:body><w:p><w:r><w:t>&lol9;</w:t></w:r></w:p></w:body></w:document>"""

QUADRATIC_BLOWUP = (
    '<?xml version="1.0"?>\n'
    f'<!DOCTYPE d [<!ENTITY a "{"A" * 50_000}">]>\n'
    f'<w:document xmlns:w="{W}"><w:body><w:p><w:r><w:t>{"&a;" * 5_000}'
    "</w:t></w:r></w:p></w:body></w:document>"
)

EXTERNAL_ENTITY = f"""<?xml version="1.0"?>
<!DOCTYPE d [<!ENTITY secret SYSTEM "file:///etc/passwd">]>
<w:document xmlns:w="{W}"><w:body><w:p><w:r><w:t>&secret;</w:t></w:r></w:p></w:body></w:document>"""


def zip_bomb(unpacked_bytes: int = 200 * 1024 * 1024) -> bytes:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml", b"\0" * unpacked_bytes)
    return buffer.getvalue()


def lying_zip(claimed_bytes: int, real_bytes: int) -> bytes:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml", b"\0" * real_bytes)
    raw = bytearray(buffer.getvalue())
    honest = real_bytes.to_bytes(4, "little")
    claimed = claimed_bytes.to_bytes(4, "little")
    start = 0
    while (found := raw.find(honest, start)) != -1:
        raw[found : found + 4] = claimed
        start = found + 4
    return bytes(raw)


def many_entries(count: int) -> bytes:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for index in range(count):
            archive.writestr(f"word/media/image{index}.png", b"x")
    return buffer.getvalue()


def escaping_entry(name: str = "../../autostart.desktop") -> bytes:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(
            "word/document.xml",
            f'<w:document xmlns:w="{W}"><w:body/></w:document>',
        )
        archive.writestr(name, "harmless looking")
    return buffer.getvalue()


def docx_holding(document_xml: str) -> bytes:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("word/document.xml", document_xml)
    return buffer.getvalue()


def crowded_directory(entries: int, claimed_entries: int | None = None) -> bytes:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED) as archive:
        archive.writestr("word/document.xml", b"<x/>")
        for index in range(entries):
            archive.writestr(f"{index:x}", b"")
    raw = bytearray(buffer.getvalue())
    if claimed_entries is not None:
        end = raw.rfind(b"PK\x05\x06")
        raw[end + 8 : end + 12] = claimed_entries.to_bytes(2, "little") * 2
    return bytes(raw)
