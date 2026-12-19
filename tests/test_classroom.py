"""Synthetic chapter exercises, permission changes and offline follow-up."""
from contextlib import closing

import pytest

from civenthra import bulk, classroom, lesson
from test_library import catalog  # noqa: F401 - admitted, indexed fixture


def check_quotes(course, body):
    assert 1 <= len(course["exercises"]) <= 3
    assert course["goal"] and course["outline"] and course["explanation"] and course["review"]
    for task in course["exercises"]:
        assert task["prompt"].count("＿＿") == 1
        assert task["prompt"].replace("＿＿", task["answer"]) == task["quote"]
        assert body.startswith(task["quote"], task["offset"])


def test_demo_needs_no_catalog(tmp_path):
    course = classroom.build(tmp_path, 0, 1)
    _, body = lesson.demo()
    check_quotes(course, body)
    assert classroom.build(tmp_path, 0, 1) == course
    evidence = classroom.followup(tmp_path, 0, 1, course["fingerprint"], "取号")
    assert "取号" in evidence["quote"] and body.startswith(evidence["quote"], evidence["offset"])
    assert not list(tmp_path.iterdir())


def test_library_is_chapter_bound(catalog, tmp_path):
    first, second = (classroom.build(tmp_path, 1, i) for i in (1, 2))
    assert first["fingerprint"] != second["fingerprint"]
    assert "Solar" in first["explanation"] and "Lunar" in second["explanation"]
    assert "Solar" not in str(second)
    with closing(bulk.connect(tmp_path)) as db:
        body = db.execute("SELECT body FROM chapter_text WHERE item=1 AND seq=2").fetchone()[0]
    check_quotes(second, body)
    key = second["fingerprint"]
    assert "Lunar" in classroom.followup(tmp_path, 1, 2, key, "lunar")["quote"]
    for query in ("Solar", ".*", "", "x" * 101, None):
        with pytest.raises(ValueError):
            classroom.followup(tmp_path, 1, 2, key, query)
    with pytest.raises(ValueError):
        classroom.followup(tmp_path, 1, 1, key, "Solar")


@pytest.mark.parametrize("mutation", ["UPDATE items SET state='downloaded'",
                                       "UPDATE chapter_text SET body='a revised chapter'"])
def test_recheck_on_followup(catalog, tmp_path, mutation):
    key = classroom.build(tmp_path, 1, 1)["fingerprint"]
    with closing(bulk.connect(tmp_path)) as db, db:
        db.execute(mutation)
    with pytest.raises(ValueError):
        classroom.followup(tmp_path, 1, 1, key, "Solar")


@pytest.mark.parametrize("item,section", [(False, 1), (0, 3), (1, True), (1, -1), (2**80, 1), (1, 1)])
def test_invalid_selection(tmp_path, item, section):
    with pytest.raises(ValueError):
        classroom.build(tmp_path, item, section)
    assert not list(tmp_path.iterdir())


def test_require_evidence(catalog, tmp_path):
    with closing(bulk.connect(tmp_path)) as db, db:
        db.execute("UPDATE chapter_text SET body='!!!'")
    with pytest.raises(ValueError, match="练习片段"):
        classroom.build(tmp_path, 1, 1)


def test_chinese_indexed_course(catalog, tmp_path):
    text = "我们去观察城市里的排队现象。\n大家预期先到的人先上车。"
    with closing(bulk.connect(tmp_path)) as db, db:
        db.execute("UPDATE chapter_text SET body=?", (text,))
    check_quotes(classroom.build(tmp_path, 1, 1), text)


def test_english_sample(tmp_path):
    course = classroom.build(tmp_path, 0, 2)
    data, _ = lesson.demo()
    body = "\n".join(part["en"] for part in data["segments"])
    check_quotes(course, body)
    assert course["title"] == data["subject_en"]
    hit = classroom.followup(tmp_path, 0, 2, course["fingerprint"], "CLINIC")
    assert "clinic" in hit["quote"] and body.startswith(hit["quote"], hit["offset"])
    with pytest.raises(ValueError):
        classroom.followup(tmp_path, 0, 1, course["fingerprint"], "排队")
