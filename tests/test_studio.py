"""Private media exports from synthetic classroom sources."""
import json

import pytest

from civenthra import progress, studio
from test_library import catalog  # noqa: F401


def plan(root, item=0, section=1):
    c = progress.request(root, dict(op="open", item=item, section=section))
    base = dict(item=item, section=section, version=c["version"], fingerprint=c["fingerprint"])
    preview = studio.request(root, dict(base, op="preview"))
    return dict(base, op="export", segments=preview["segments"], confirmed=True,
                avatar=False, narration=False, h3=False, mp4=False)


def test_review_first(tmp_path, monkeypatch):
    monkeypatch.setattr(studio.shutil, "which", lambda _: None)
    body = plan(tmp_path)
    for change in (dict(confirmed=1), dict(fingerprint="stale"), dict(version=42),
                   dict(avatar=True), dict(mp4=True), dict(output="../"), dict(segments=[])):
        with pytest.raises(ValueError):
            studio.request(tmp_path, dict(body, **change))
    body["segments"][1]["quote"] = "invented"
    with pytest.raises(ValueError):
        studio.request(tmp_path, body)
    assert not list(tmp_path.iterdir())


def test_private_chapter(catalog, tmp_path):
    body = plan(tmp_path, 1)
    body["segments"][1]["zh"] = "从这里开始。"
    studio.request(tmp_path, body)
    folder, = (tmp_path / "lessons").iterdir()
    data = json.loads((folder / "lesson.json").read_text("utf8"))
    assert data["source"]["item"] == 1 and "Solar" in str(data)
    assert [s["end"] for s in data["segments"]] == [10, 20, 30, 40, 50, 60]
    captions = (folder / "captions.srt").read_text("utf8")
    assert "从这里开始。" in captions and captions.count("-->") == 6
    assert "00:01:00,000" in captions and (folder / "index.html").exists()


def test_no_partial_package(tmp_path, monkeypatch):
    body = plan(tmp_path)
    def revoke(*args):
        raise ValueError("expired")
    monkeypatch.setattr(studio.lesson.lesson_media, "revalidate", revoke)
    with pytest.raises(ValueError):
        studio.request(tmp_path, body)
    assert not list((tmp_path / "lessons").iterdir())


def test_english_sample_media(tmp_path):
    body = plan(tmp_path, section=2)
    assert "clinic" in body["segments"][4]["quote"]
    studio.request(tmp_path, body)
    folder, = (tmp_path / "lessons").iterdir()
    captions = (folder / "captions.srt").read_text("utf8")
    assert all(s["quote"] in captions and s["zh"] in captions for s in body["segments"])
