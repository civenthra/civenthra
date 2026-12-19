"""Synthetic admitted book, no network or real inference."""
import json
from contextlib import closing

import pytest

from civenthra import bulk, translate
from civenthra.collect import CollectionError
from civenthra.study_tools import StudyError, execute, plan
from test_library import catalog  # noqa: F401 - shared admission fixture


def test_read_only_and_bounded(tmp_path):
    assert plan("导出原文 #1 ../private", tmp_path) is None
    assert plan("翻译 #1 http://example.org", tmp_path) is None
    assert plan("搜索书库 月球", tmp_path)["action"] == "search"
    with pytest.raises(StudyError):
        plan("翻译 #1", tmp_path)
    assert not list(tmp_path.iterdir())


def test_search_and_export(catalog, tmp_path):
    result = execute(plan("搜索书库 Lunar", tmp_path), tmp_path)
    assert "Lunar cycle" in result["summary"] and "#1" in result["summary"]
    task = plan("导出原文 #1", tmp_path)
    assert not (tmp_path / "exports").exists()
    assert execute(task, tmp_path) == execute(task, tmp_path)
    path, = (tmp_path / "exports").iterdir()
    assert len(path.read_text(encoding="utf8").splitlines()) == 2
    path.write_text("do not replace", encoding="utf8")
    with pytest.raises(StudyError):
        execute(task, tmp_path)
    assert path.read_text(encoding="utf8") == "do not replace"


def test_resume_after_interruption(catalog, tmp_path, monkeypatch):
    calls = []

    def fake(body, **options):
        assert options == dict(model="local", port=8080, target="zh-CN")
        calls.append(body)
        if len(calls) == 2:
            raise CollectionError("synthetic")
        return "译稿"

    monkeypatch.setattr(translate, "translate_chapter", fake)
    task = plan("翻译 #1", tmp_path)
    assert not calls and "翻译许可" in task["summary"]
    with pytest.raises(StudyError):
        execute(task, tmp_path)
    with pytest.raises(StudyError):
        plan("导出译文 #1", tmp_path)
    assert "新增 1 节" in execute(plan("翻译 #1", tmp_path), tmp_path)["summary"]
    assert "新增 0 节" in execute(task, tmp_path)["summary"]
    assert len(calls) == 3 and calls[1] == calls[2]
    execute(plan("导出译文 #1", tmp_path), tmp_path)
    path, = (tmp_path / "exports").iterdir()
    assert [json.loads(line)["text"] for line in path.read_text(encoding="utf8").splitlines()] == ["译稿"] * 2


@pytest.mark.parametrize("mutation", ["UPDATE items SET state='downloaded'",
                                       "UPDATE chapter_text SET body='replacement'"])
def test_changed_after_preview(catalog, tmp_path, mutation):
    task = plan("导出原文 #1", tmp_path)
    with closing(bulk.connect(tmp_path)) as db, db:
        db.execute(mutation)
    with pytest.raises(StudyError):
        execute(task, tmp_path)
    assert not (tmp_path / "exports").exists()


def test_english_commands(catalog, tmp_path, monkeypatch):
    calls = []

    def fake(body, **options):
        assert options == dict(model="local", port=8080, target="zh-CN")
        calls.append(body)
        return "译稿"

    monkeypatch.setattr(translate, "translate_chapter", fake)
    task = plan("Translate #1", tmp_path)
    assert task["locale"] == "en" and "translation rights" in task["summary"]
    assert "127.0.0.1:8080" in task["summary"] and "Simplified Chinese" in task["summary"]
    assert not calls
    with pytest.raises(StudyError, match="Incomplete"):
        plan("Export translation #1", tmp_path)
    assert "Export translation #1" in execute(task, tmp_path)["summary"]
    assert len(calls) == 2
    for command, zh in [("Export original", "导出原文"), ("Export translation", "导出译文")]:
        preview = plan(f"{command} #1", tmp_path)
        assert preview["fingerprint"] == plan(f"{zh} #1", tmp_path)["fingerprint"]
        assert "exports/" in preview["summary"]
        assert "Exported 2 chapters" in execute(preview, tmp_path)["summary"]
    assert len(list((tmp_path / "exports").iterdir())) == 2


def test_english_commands_stay_bounded(catalog, tmp_path):
    for command in ("Translate #1 http://example.org", "Export original #1 ../private", "Translate #0"):
        assert plan(command, tmp_path) is None
    task = plan("EXPORT ORIGINAL #1", tmp_path)
    with closing(bulk.connect(tmp_path)) as db, db:
        db.execute("UPDATE chapter_text SET body='replacement'")
    with pytest.raises(StudyError, match="Library changed"):
        execute(task, tmp_path)
    assert not (tmp_path / "exports").exists()
