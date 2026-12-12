"""Streaming UTF-8 and local PDF extraction for reviewed library files."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

MAX_CHARS = 20_000
MAX_PAGES = 10_000
MAX_PAGE_BYTES = 2 * 1024 * 1024
_HEADING = re.compile(
    r"(?:#{1,6}\s+\S|第\s*[一二三四五六七八九十百千万零〇两0-9０-９]+\s*[章篇卷部节]"
    r"|(?:chapter|book|part|section)\s+(?:[0-9]+|[ivxlcdm]+|one|two|three|four|five|six|seven|eight|nine|ten)\b)",
    re.I,
)


def _run(tool, args, folder):
    exe = shutil.which(tool)
    if not exe:
        raise ValueError(f"missing optional local executable: {tool}")
    try:
        with tempfile.TemporaryFile(dir=folder) as out:
            subprocess.run([exe, *args], cwd=folder, stdin=subprocess.DEVNULL,
                           stdout=out, stderr=subprocess.DEVNULL, check=True,
                           timeout=120, env=dict(os.environ, LC_ALL="C"))
            if out.tell() > MAX_PAGE_BYTES:
                raise ValueError(f"{tool} exceeded local output limit")
            out.seek(0)
            return out.read().decode("utf-8-sig")
    except subprocess.TimeoutExpired as exc:
        raise ValueError(f"{tool} timed out") from exc
    except subprocess.CalledProcessError as exc:
        raise ValueError(f"{tool} failed (exit {exc.returncode})") from exc


def _rapid_reader():
    try:
        from rapidocr_onnxruntime import RapidOCR
        return RapidOCR()
    except Exception as exc:
        raise ValueError("RapidOCR unavailable; check local rapidocr-onnxruntime installation") from exc


def _pdf_lines(path, ocr, language, engine):
    reader = None
    with tempfile.TemporaryDirectory() as folder:
        info = _run("pdfinfo", [str(path)], folder)
        pages = re.search(r"(?m)^Pages:[ \t]*([0-9]+)", info)
        if not pages or not 1 <= int(pages[1]) <= MAX_PAGES:
            raise ValueError(f"invalid PDF page count or over {MAX_PAGES} pages")
        for n in range(1, int(pages[1]) + 1):
            page = ["-f", str(n), "-l", str(n)]
            text = ""
            try:
                if ocr != "always":
                    text = _run("pdftotext", [*page, "-enc", "UTF-8", str(path), "-"], folder)
                if ocr == "always" or (ocr == "auto" and not any(c.isalnum() for c in text)):
                    image = Path(folder) / "page.png"
                    image.unlink(missing_ok=True)
                    _run("pdftoppm", [*page, "-singlefile", "-scale-to", "2600",
                                      "-png", str(path), "page"], folder)
                    if not image.is_file():
                        raise ValueError("no rendered page")
                    if engine == "rapidocr":
                        if reader is None:
                            reader = _rapid_reader()
                        try:
                            rows, _ = reader(str(image))
                            text = "\n".join(line[1] for line in rows or [])
                        except Exception as exc:
                            raise ValueError("local RapidOCR failed") from exc
                    else:
                        text = _run("tesseract", ["page.png", "stdout", "-l", language], folder)
            except ValueError as exc:
                raise ValueError(f"PDF page {n}: {exc}") from exc
            yield from text.splitlines(keepends=True)
            yield "\n"


def _lines(path, ocr, language, engine):
    if path.suffix.lower() == ".txt":
        with path.open(encoding="utf-8-sig") as stream:
            yield from iter(lambda: stream.readline(MAX_CHARS), "")
    elif path.suffix.lower() == ".pdf":
        yield from _pdf_lines(path, ocr, language, engine)
    else:
        raise ValueError("expected a TXT or PDF file")


def iter_chapters(path: Path, *, ocr="auto", language="eng", engine="tesseract"):
    """Yield (heading, text) pairs. Keep heading lines in the original text."""
    if engine not in ("tesseract", "rapidocr"):
        raise ValueError("invalid OCR engine")
    if ocr not in ("auto", "always", "never"):
        raise ValueError("ocr must be auto, always or never")
    if not re.fullmatch(r"[A-Za-z0-9_]+(?:\+[A-Za-z0-9_]+)*", language) or len(language) > 100:
        raise ValueError("invalid OCR language, expected e.g. eng or eng+chi_sim")
    heading, part, length = "Text", 1, 0
    pending = []
    emitted = False
    for line in _lines(Path(path).resolve(), ocr, language, engine):
        if "\x00" in line:
            raise ValueError("binary data in extracted text")
        candidate = line.strip()
        new_heading = len(candidate) <= 140 and _HEADING.match(candidate)
        for start in range(0, len(line), MAX_CHARS):
            chunk = line[start:start + MAX_CHARS]
            if new_heading or length + len(chunk) > MAX_CHARS:
                text = "".join(pending).strip()
                if text:
                    yield (heading if part == 1 else f"{heading} ({part})"), text
                    emitted = True
                    part += 1
                pending, length = [], 0
            if new_heading:
                heading, part = candidate, 1
            pending.append(chunk)
            length += len(chunk)
    text = "".join(pending).strip()
    if text:
        yield (heading if part == 1 else f"{heading} ({part})"), text
    elif not emitted:
        raise ValueError("no readable text; check the file or enable local OCR")
