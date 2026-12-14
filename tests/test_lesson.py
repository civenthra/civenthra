"""Exercise the lesson workflow without a model, credentials or remote data."""
import io
import json
import sqlite3
from types import SimpleNamespace
from contextlib import closing

import pytest

from civenthra import lesson


def test_example(tmp_path):
    output = tmp_path / "demo"
    args = ["demo", "--output", str(output)]
    assert lesson.main(args) == 0
    assert (output / "index.html").is_file()
    srt = (output / "captions.srt").read_text(encoding="utf8")
    assert srt.count(" --> ") == 6 and "00:01:00,000" in srt
    with pytest.raises(SystemExit):
        lesson.main(args)


@pytest.fixture
def draft(tmp_path, monkeypatch):
    sample, body = lesson.demo()
    with closing(sqlite3.connect(tmp_path / "catalog.sqlite3")) as db, db:
        db.executescript(lesson.library.SCHEMA)
        db.execute("CREATE TABLE items(id INTEGER, state TEXT, sha256 TEXT, record TEXT)")
        record = dict(title="Example", uid="demo", landing_url="https://example.org")
        db.execute("INSERT INTO items VALUES(1,'admitted','abc',?)", (json.dumps(record),))
        db.execute("INSERT INTO books_indexed VALUES(1,'abc','test',1)")
        lesson.library.add(db, 1, 1, "Example", body)

    class Local:
        def __init__(self, host, port, timeout):
            assert (host, port) == ("127.0.0.1", 8080)

        def request(self, method, url, payload, headers):
            assert (method, url) == ("POST", "/v1/chat/completions")
            assert json.loads(json.loads(payload)["messages"][1]["content"])["passage"] == body

        def getresponse(self):
            content = json.dumps({"segments": sample["segments"]})
            choice = dict(finish_reason="stop", message=dict(content=content))
            stream = io.BytesIO(json.dumps({"choices": [choice]}).encode())
            stream.status = 200
            return stream

        def close(self):
            pass

    monkeypatch.setattr(lesson.library.transfer, "verified_path", lambda *a: None)
    monkeypatch.setattr(lesson.http.client, "HTTPConnection", Local)
    base = ["--workspace", str(tmp_path)]
    review = tmp_path / "review"
    lesson.main(base + ["draft", "--subject", "排队", "--subject-en", "Queues", "--item", "1",
                        "--model", "local", "--confirm-permission", "--output", str(review)])
    path = review / "draft.json"
    args = base + ["build", "--draft", str(path), "--output", str(tmp_path / "out"), "--confirm-reviewed"]
    return path, args


def test_review(draft, tmp_path):
    path, args = draft
    with pytest.raises(SystemExit):
        lesson.main(args[:-1])
    assert lesson.main(args) == 0
    package = json.loads((tmp_path / "out/lesson.json").read_text(encoding="utf8"))
    assert package["source"] == json.loads(path.read_text(encoding="utf8"))["source"]
    assert package["segments"][-1]["end"] == 60


@pytest.mark.parametrize("field,value", [("quote", "invented evidence"), ("video", "injected.mp4"),
                                         ("zh", "English only"), ("en", "one\ntwo")])
def test_reject_edits(draft, field, value, tmp_path):
    path, args = draft
    data = json.loads(path.read_text(encoding="utf8"))
    data["segments"][0][field] = value
    path.write_text(json.dumps(data))
    with pytest.raises(SystemExit):
        lesson.main(args)
    assert not (tmp_path / "out").exists()


def test_changed_section(draft, tmp_path):
    with closing(sqlite3.connect(tmp_path / "catalog.sqlite3")) as db, db:
        db.execute("UPDATE chapter_text SET body=body || 'extra'")
    with pytest.raises(SystemExit):
        lesson.main(draft[1])


def test_failed_media(draft, tmp_path, monkeypatch):
    def fail(data, folder, **kwargs):
        (folder / "partial").touch()
        raise ValueError("bad media")

    monkeypatch.setattr(lesson.lesson_media, "prepare", fail)
    with pytest.raises(SystemExit):
        lesson.main(draft[1])
    assert not (tmp_path / "out").exists() and not list(tmp_path.rglob("partial"))


def test_video_export(tmp_path, monkeypatch):
    video = lesson.lesson_video
    monkeypatch.setattr(video.shutil, "which", lambda name: name)
    seen = []

    def encode(cmd, cwd, check, timeout, **kwargs):
        if cmd[0] == "ffprobe":
            assert cmd[-1] == "lesson.mp4" and kwargs["capture_output"]
            return SimpleNamespace(stdout=json.dumps({"streams": [
                dict(codec_type="video", start_time="0", duration="60")]}))
        assert check and timeout and "overlay.ass" in cmd[cmd.index("-filter_complex")+1]
        assert (cwd / "overlay.ass").read_text(encoding="utf8").count("Dialogue:") == 30
        seen.append(cmd)
        (cwd / "lesson.mp4").touch()

    monkeypatch.setattr(video.subprocess, "run", encode)
    dest = tmp_path / "course"
    lesson.main(["demo", "--output", str(dest), "--mp4"])
    assert (dest / "lesson.mp4").exists() and not (dest / "overlay.ass").exists()
    assert "-i" not in seen[0]


def test_missing_encoder(tmp_path, monkeypatch):
    monkeypatch.setattr(lesson.lesson_video.shutil, "which", lambda name: None)
    with pytest.raises(SystemExit):
        lesson.main(["demo", "--output", str(tmp_path / "out"), "--mp4"])
    assert not (tmp_path / "out").exists()


def test_caption_literals():
    data, _ = lesson.demo()
    data["subject"] = "{\\pos(0,0)}\nDialogue:"
    script = lesson.lesson_video.titles(data)
    assert "\\pos(0,0)" not in script
    assert sum(line.startswith("Dialogue:") for line in script.splitlines()) == 30
