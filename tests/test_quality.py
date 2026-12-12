import json

import pytest

from civenthra.quality import inspect_file


def test_text_signals_do_not_expose_excerpts(tmp_path):
    path = tmp_path / "book.txt"
    path.write_bytes(b"[Page 1]\nPage 3\n" + b"private line here\n" * 10 + b"\xff" * 20)
    result = inspect_file(path, {"title": "Distinctive title"})
    assert result["size"] == path.stat().st_size
    assert result["numbering_gaps"] == 1
    assert set(result["flags"]) == {"short_text", "ocr_noise", "repeated_lines",
                                    "page_number_gaps", "title_not_found"}
    assert "private" not in json.dumps(result)


def test_unicode_title_and_bounded_single_line(tmp_path):
    path = tmp_path / "book.txt"
    path.write_text("數學：１\n第 1 页\n第 2 页\n" + "A" * 2_100_000, encoding="utf-8")
    result = inspect_file(path, {"title": "數學 1"})
    assert result["sampled"] and result["characters_checked"] == 2_000_000
    assert result["page_markers"] == 2
    assert result["flags"] == []


def test_pdf_marker_hints_only(tmp_path):
    path = tmp_path / "book.pdf"
    path.write_bytes(b"%PDF-1.4\n/Type/Pages /Type /Page BT\n%%EOF")
    result = inspect_file(path, {})
    assert result["page_markers"] == 1 and result["text_marker"]
    assert not result["flags"] and result["limitation"]
    path.write_bytes(b"x" * 300000 + b"/Type /Page BT" + b"x" * 300000)
    result = inspect_file(path, {})
    assert result["sampled"]
    assert set(result["flags"]) == {"pdf_header_missing", "pdf_eof_missing",
                                    "pdf_pages_unconfirmed", "pdf_text_unconfirmed"}


def test_refuse_unrecognized_format(tmp_path):
    path = tmp_path / "book.bin"
    path.write_bytes(b"binary")
    with pytest.raises(ValueError):
        inspect_file(path, {})
