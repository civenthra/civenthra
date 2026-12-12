"""Portable lesson playback and media boundaries."""

import json

import pytest

from civenthra.lesson_player import render


@pytest.fixture
def lesson():
    return {
        "subject": "社会学",
        "subject_en": "Sociology",
        "source": {"title": "Example", "url": "https://example.org"},
        "segments": [
            {"start": 0, "end": 30, "zh": "甲", "en": "A", "scene": "First"},
            {"start": 30, "end": 60, "zh": "乙", "en": "B", "scene": "Second"},
        ],
    }


def test_lesson_data_cannot_end_script(lesson):
    lesson["source"]["title"] = "</script><script>alert(1)</script>"
    html = render(lesson)
    assert html.count("</script>") == 1
    data = html.split("const lesson = ", 1)[1].split(";\n", 1)[0]
    assert json.loads(data) == lesson
    assert "default-src 'none'" in html
    assert "v.localService" in html
    assert "innerHTML" not in html


def test_explicit_local_files(lesson):
    lesson.update(avatar="avatar.mp4", narration="narration.wav")
    lesson["segments"][1]["video"] = "scene-02.mp4"
    html = render(lesson)
    for filename in ("avatar.mp4", "narration.wav", "scene-02.mp4"):
        assert filename in html


@pytest.mark.parametrize("path", [
    "https://example.org/clip.mp4", "//example.org/clip.mp4", "../clip.mp4",
    r"\\example.org\clip.mp4", "clip.mp4?foo", "clip.wav", "file:///clip.mp4",
])
def test_only_local_video(lesson, path):
    lesson["segments"][0]["video"] = path
    with pytest.raises(ValueError):
        render(lesson)


def test_reject_wrong_recording_extension(lesson):
    lesson["narration"] = "recording.mp4"
    with pytest.raises(ValueError):
        render(lesson)
