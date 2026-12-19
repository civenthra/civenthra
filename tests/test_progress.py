"""Offline classroom persistence and read-only boundaries."""
import pytest

from civenthra import progress

DEMO = dict(item=0, section=1)


def test_resume_edit_reset(tmp_path):
    def call(op, **args):
        return progress.request(tmp_path, dict(DEMO, op=op, **args))

    lesson = call("open")
    first = lesson["exercises"][0]
    fp = lesson["fingerprint"]
    assert call("ask", query="排队", fingerprint=fp)["quote"]
    auth = dict(version=0, fingerprint=fp, confirmed=True)
    for invalid in (dict(confirmed=False), dict(version=True), dict(index=-1),
                    dict(fingerprint="different"), dict(answer=""), dict(output="anything")):
        with pytest.raises(ValueError):
            call("answer", **(dict(auth, index=0, answer=first["answer"]) | invalid))
    assert not list(tmp_path.iterdir())
    wrong = call("answer", **auth, index=0, answer="测试错误答案")
    assert not wrong["correct"] and not wrong["completed"]
    done = call("answer", **auth, index=0, answer=first["answer"])
    assert done["correct"] and call("open")["completed"] == [0]
    with pytest.raises(ValueError):
        call("reset", **auth)
    auth.update(version=done["version"])
    edits = {k: lesson[k] for k in progress.LIMITS}
    edits["goal"] = "从诊所等候理解社会规范"
    current = call("edit", **auth, **edits)
    assert current == call("open") and current["completed"] == [0]
    assert current["goal"] == edits["goal"] and current["exercises"] == lesson["exercises"]
    assert progress.request(tmp_path / "other", dict(DEMO, op="open")) == lesson
    assert not (tmp_path / ".private" / "knowledge.sqlite3").exists()
    assert call("reset", **dict(auth, version=current["version"])) == call("open") == lesson
    with pytest.raises(ValueError):
        call("edit", **auth, **edits)


def test_english_progress_is_independent(tmp_path):
    start = dict(op="open", item=0, section=2)
    course = progress.request(tmp_path, start)
    for index, exercise in enumerate(course["exercises"]):
        course = progress.request(tmp_path, dict(start, op="answer", index=index, answer=exercise["answer"],
                                                 version=course["version"], confirmed=True,
                                                 fingerprint=course["fingerprint"]))
        assert course["correct"]
    assert progress.request(tmp_path, start)["completed"] == [0, 1, 2]
    assert progress.request(tmp_path, dict(DEMO, op="open"))["completed"] == []
