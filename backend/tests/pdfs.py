def _escape(line: str) -> str:
    return line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _stream(lines: list[str], leading: int) -> bytes:
    ops = ["BT", "/F1 12 Tf", f"{leading} TL", "72 720 Td"]
    for line in lines:
        if line:
            ops.append(f"({_escape(line)}) Tj")
        ops.append("T*")
    ops.append("ET")
    return "\n".join(ops).encode("latin-1")


def pdf_with(*pages: list[str], leading: int = 14) -> bytes:
    font_id = 3
    bodies: dict[int, bytes] = {
        font_id: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    }
    page_ids: list[int] = []
    next_id = font_id + 1
    for lines in pages:
        page_id, content_id = next_id, next_id + 1
        next_id += 2
        data = _stream(lines, leading)
        bodies[page_id] = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Contents {content_id} 0 R "
            f"/Resources << /Font << /F1 {font_id} 0 R >> >> >>"
        ).encode()
        bodies[content_id] = (
            b"<< /Length " + str(len(data)).encode() + b" >>\nstream\n" + data + b"\nendstream"
        )
        page_ids.append(page_id)

    bodies[1] = b"<< /Type /Catalog /Pages 2 0 R >>"
    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    bodies[2] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode()

    out = bytearray(b"%PDF-1.4\n")
    offsets: dict[int, int] = {}
    for object_id in sorted(bodies):
        offsets[object_id] = len(out)
        out += f"{object_id} 0 obj\n".encode() + bodies[object_id] + b"\nendobj\n"

    xref_at = len(out)
    highest = max(bodies)
    out += f"xref\n0 {highest + 1}\n".encode() + b"0000000000 65535 f \n"
    for object_id in range(1, highest + 1):
        out += f"{offsets[object_id]:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {highest + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_at}\n%%EOF\n"
    ).encode()
    return bytes(out)
