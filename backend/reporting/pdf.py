"""Render the report with PDF base fonts in the existing minimal API image."""

from io import BytesIO
from textwrap import wrap

from backend.reporting.presentation import report_identity, report_tables, report_text

_WIDTH = 612
_HEIGHT = 792
_MARGIN = 48
_BODY_WIDTH = _WIDTH - _MARGIN * 2
_START = 730
_BOTTOM = 54
_LINE = 14


def _draw(text: str, y: int, font: str, size: int) -> str:
    # Courier's glyph advance is 0.6 em. Fit a long identifier as one token.
    fitted = min(size, _BODY_WIDTH / (0.6 * max(1, len(text))))
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    return f"BT /{font} {fitted:.2f} Tf 1 0 0 1 {_MARGIN} {y} Tm ({escaped}) Tj ET"


def _pages(data: dict) -> list[bytes]:
    pages = []
    content: list[str] = []
    y = _START

    def flush() -> None:
        content.insert(0, "0.10 0.17 0.24 rg")
        content.append(_draw(f"Page {len(pages) + 1}", 28, "Body", 9))
        pages.append(("\n".join(content) + "\n").encode("cp1252"))
        content.clear()

    def add(lines: list[tuple[str, str, int]]) -> None:
        nonlocal y
        if y - _LINE * len(lines) < _BOTTOM and len(lines) * _LINE < _START - _BOTTOM:
            flush()
            y = _START
        for text, font, size in lines:
            if y < _BOTTOM:
                flush()
                y = _START
            content.append(_draw(text, y, font, size))
            y -= _LINE

    add([("Genesis evidence report", "Heading", 19), ("", "Body", 9)])
    add([(f"{label}: {value}", "Body", 9) for label, value in report_identity(data)])
    for table in report_tables(data):
        rows = iter(table.rows)
        first = next(rows, None)
        heading = ("", "Body", 9), (table.title, "Heading", 13)
        if first is None:
            add([*heading, ("No records.", "Body", 9)])
            continue

        def field_lines(row: tuple) -> list[tuple[str, str, int]]:
            return [
                (line, "Body", 9)
                for label, value in zip(table.columns, row, strict=True)
                for line in wrap(
                    f"{label}: {report_text(value)}",
                    width=92, break_long_words=False, break_on_hyphens=False,
                )
            ]

        add([*heading, *field_lines(first)])
        for row in rows:
            add([("", "Body", 9), *field_lines(row)])
    flush()
    return pages


def pdf_report(data: dict) -> bytes:
    pages = _pages(data)
    page_ids = [6 + 2 * index for index in range(len(pages))]
    kids = " ".join(f"{number} 0 R" for number in page_ids)
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Count {len(pages)} /Kids [{kids}] >>".encode("ascii"),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier /Encoding /WinAnsiEncoding >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier-Bold /Encoding /WinAnsiEncoding >>",
    ]
    for number, stream in zip(page_ids, pages, strict=True):
        objects.extend((
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"endstream",
            (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {_WIDTH} {_HEIGHT}] "
                f"/Resources << /Font << /Body 3 0 R /Heading 4 0 R >> >> "
                f"/Contents {number - 1} 0 R >>"
            ).encode("ascii"),
        ))

    output = BytesIO()
    output.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for index, payload in enumerate(objects, start=1):
        offsets.append(output.tell())
        output.write(f"{index} 0 obj\n".encode("ascii") + payload + b"\nendobj\n")
    xref = output.tell()
    output.write(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for offset in offsets:
        output.write(f"{offset:010d} 00000 n \n".encode("ascii"))
    output.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref}\n%%EOF\n".encode("ascii")
    )
    return output.getvalue()
