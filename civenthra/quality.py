"""Bounded local review hints. Never certify completeness, extract PDFs or expose excerpts."""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

_EDGE = 256 * 1024
_PAGE = re.compile(r"\[?(?:page\s+([0-9]{1,6})|第\s*([0-9]{1,6})\s*页)\]?", re.I)


def _compact(text):
    return "".join(c for c in unicodedata.normalize("NFKC", text).casefold() if c.isalnum())


def _text(stream, title):
    # Read bounded lines, including when an OCR engine emitted no line breaks.
    chars = visible = noise = markers = gaps = lines = repeats = 0
    seen = set()
    previous = None
    first = []
    while chars < 2_000_000:
        chunk = stream.readline(min(8192, 2_000_000 - chars))
        if not chunk:
            break
        if chars < 32768:
            first.append(chunk)
        chars += len(chunk)
        line = chunk.strip()
        visible += sum(not c.isspace() for c in line)
        noise += sum(c == "\ufffd" or (not c.isprintable() and not c.isspace()) for c in line)
        page = _PAGE.fullmatch(line)
        if page:
            number = int(page[1] or page[2])
            markers += 1
            if previous is not None and number > previous + 1:
                gaps += 1
            previous = number
        if 12 <= len(line) < 8192 and lines < 25000:
            lines += 1
            key = hash(line)
            repeats += key in seen
            seen.add(key)
    flags = []
    if visible < 500:
        flags.append("short_text")
    if noise >= 5 and noise * 100 >= visible:
        flags.append("ocr_noise")
    if gaps:
        flags.append("page_number_gaps")
    if lines >= 10 and repeats * 4 >= lines:
        flags.append("repeated_lines")
    expected = _compact(title[:512])
    if expected and expected not in _compact("".join(first)):
        flags.append("title_not_found")
    return dict(flags=flags, sampled=bool(stream.read(1)), characters_checked=chars,
                noise_characters=noise, page_markers=markers, numbering_gaps=gaps,
                lines_compared=lines, repeated_lines=repeats)


def _pdf(stream, size):
    # Raw markers may be compressed, absent or misleading. Never interpret PDF objects.
    head = stream.read(_EDGE)
    stream.seek(max(len(head), size - _EDGE))
    tail = stream.read(_EDGE)
    edges = (head, tail) if size > 2 * _EDGE else (head + tail,)
    header = head.startswith(b"%PDF-")
    eof = b"%%EOF" in edges[-1][-4096:]
    pages = sum(len(re.findall(rb"/Type\s*/Page\b", part)) for part in edges)
    text = any(re.search(rb"\bBT\b|/ToUnicode\b", part) for part in edges)
    flags = []
    if not header:
        flags.append("pdf_header_missing")
    if not eof:
        flags.append("pdf_eof_missing")
    if not pages:
        flags.append("pdf_pages_unconfirmed")
    if not text:
        flags.append("pdf_text_unconfirmed")
    return dict(flags=flags, sampled=size > 2 * _EDGE, header=header, eof=eof,
                page_markers=pages, text_marker=text,
                limitation="Raw markers only. No PDF extraction or completeness guarantee.")


def inspect_file(path: Path, record: dict) -> dict:
    """Inspect a verified local TXT or PDF. Flags are manual review prompts only."""
    size = path.stat().st_size
    kind = path.suffix.lower()
    if kind == ".pdf":
        with path.open("rb") as stream:
            result = _pdf(stream, size)
    elif kind == ".txt":
        with path.open(encoding="utf-8-sig", errors="replace") as stream:
            result = _text(stream, record.get("title") or "")
    else:
        raise ValueError("only TXT and PDF files support quality checks")
    return dict(size=size, format=kind[1:], **result)
