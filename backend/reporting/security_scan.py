"""Render a bounded, plain-text PDF of the admitted security scan."""

from backend.analyzers.security.pipeline import Scan

LINES_PER_PAGE = 43


def _literal(text: str) -> bytes:
    raw = text.encode("ascii")
    return raw.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


def security_pdf(scan: Scan) -> bytes:
    public = scan.public
    lines = [
        "Project Genesis - Security review",
        f"Snapshot: {public['scope']['baseline_sha256']}",
        f"Status: {public['status']}",
        "Security findings require manual review.",
    ]
    for item in public["scanners"]:
        lines.append(
            f"{item['tool']['tool_id']}: {item['status']} (scope {item['in_scope_files']})",
        )
    for finding in public["findings"]:
        text = f"{finding['tool']} / {finding['rule_id']}: {finding['excerpt']}"
        lines.extend(text[n:n + 82] for n in range(0, len(text), 82))
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    pages = []
    for index in range(0, len(lines), LINES_PER_PAGE):
        page_id = len(objects) + 1
        stream_id = page_id + 1
        pages.append(f"{page_id} 0 R")
        page = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {stream_id} 0 R >>"
        )
        objects.append(page.encode("ascii"))
        content = b"BT /F1 10 Tf 15 TL 42 744 Td\n"
        for line in lines[index:index + LINES_PER_PAGE]:
            content += b"(" + _literal(line) + b") Tj T*\n"
        content += b"ET\n"
        objects.append(
            f"<< /Length {len(content)} >>\nstream\n".encode("ascii") + content + b"endstream",
        )
    objects[1] = (
        f"<< /Type /Pages /Kids [{' '.join(pages)}] /Count {len(pages)} >>".encode("ascii")
    )
    output = bytearray(b"%PDF-1.4\n")
    positions = [0]
    for number, value in enumerate(objects, 1):
        positions.append(len(output))
        output.extend(f"{number} 0 obj\n".encode("ascii") + value + b"\nendobj\n")
    start = len(output)
    output.extend(f"xref\n0 {len(positions)}\n0000000000 65535 f \n".encode("ascii"))
    for position in positions[1:]:
        output.extend(f"{position:010d} 00000 n \n".encode("ascii"))
    output.extend(
        f"trailer\n<< /Size {len(positions)} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode(),
    )
    return bytes(output)
