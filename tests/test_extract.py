import subprocess
from pathlib import Path

import pytest

from civenthra import extract


def test_headings_and_continuations(tmp_path):
    path = tmp_path / "text.txt"
    path.write_text("\ufeffPreface\nCHAPTER IV. Test\nWords\n第一章 甲\n乙\n# Summary\n" + "字"*41000,
                    encoding="utf-8")
    chunks = list(extract.iter_chapters(path))
    assert [k for k, _ in chunks][:4] == ["Text", "CHAPTER IV. Test", "第一章 甲", "# Summary"]
    assert all(k and 0 < len(text) <= 20_000 for k, text in chunks)
    assert "".join(t for _, t in chunks).count("字") == 41000


@pytest.mark.parametrize("data", [b"\n  ", b"text\x00", b"\xff"])
def test_invalid_text(tmp_path, data):
    path = tmp_path / "file.txt"
    path.write_bytes(data)
    with pytest.raises(ValueError):
        list(extract.iter_chapters(path))


@pytest.mark.parametrize("ocr,expected", [("auto", 1), ("always", 2), ("never", 0)])
def test_per_page_ocr(tmp_path, monkeypatch, ocr, expected):
    calls = []
    def command(tool, args, folder):
        calls.append(tool)
        if tool == "pdfinfo":
            return "Pages: 2\n"
        if tool == "pdftotext":
            return "Chapter I\nNative text" if args[1] == "1" else "\f"
        if tool == "pdftoppm":
            assert args[1] == args[3]
            (Path(folder) / "page.png").touch()
            return ""
        assert tool == "tesseract" and args[-1] == "eng+chi_sim"
        return "第二章\n识别结果"
    monkeypatch.setattr(extract, "_run", command)
    chapters = list(extract.iter_chapters(tmp_path / "book.pdf", ocr=ocr, language="eng+chi_sim"))
    assert len(chapters) == (1 if ocr == "never" else 2)
    assert calls.count("tesseract") == calls.count("pdftoppm") == expected
    assert calls.count("pdftotext") == (0 if ocr == "always" else 2)


def test_invalid_tools_and_options(tmp_path, monkeypatch):
    monkeypatch.setattr(extract.shutil, "which", lambda _: None)
    for opts, match in [({}, "pdfinfo"), ({"language": "../eng"}, "language"), ({"ocr": "on"}, "ocr")]:
        with pytest.raises(ValueError, match=match):
            list(extract.iter_chapters(tmp_path / "book.pdf", **opts))
    monkeypatch.setattr(extract, "_run", lambda *a: "Pages: 10001")
    with pytest.raises(ValueError, match="page count"):
        list(extract.iter_chapters(tmp_path / "book.pdf"))


def test_command_timeout(tmp_path, monkeypatch):
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("tool", 120)
    monkeypatch.setattr(extract.shutil, "which", lambda _: "tool")
    monkeypatch.setattr(extract.subprocess, "run", timeout)
    with pytest.raises(ValueError, match="timed out"):
        list(extract.iter_chapters(tmp_path / "book.pdf"))


def test_optional_rapid_engine(tmp_path, monkeypatch):
    def tool(name, args, folder):
        if name == "pdfinfo":
            return "Pages: 1"
        assert name == "pdftoppm"
        (Path(folder) / "page.png").touch()
    monkeypatch.setattr(extract, "_run", tool)
    monkeypatch.setattr(extract, "_rapid_reader", lambda: lambda _: ([(None, "光学识别", 0.9)], None))
    result = list(extract.iter_chapters(tmp_path / "image.pdf", ocr="always", engine="rapidocr"))
    assert result == [("Text", "光学识别")]
