from types import SimpleNamespace

import pytest

from civenthra import center


def test_demo(tmp_path):
    dest = tmp_path / "demo"
    center.invoke(tmp_path, "demo", "--output", str(dest))
    assert (dest / "index.html").is_file()


def test_no_catalog(tmp_path):
    with pytest.raises(ValueError, match="missing bulk catalog"):
        center.invoke(tmp_path, "list")


def test_query_is_data(monkeypatch, tmp_path):
    def capture(cmd, **kwargs):
        assert cmd[-3:] == ["ask", "--", "--model=not-an-option"]
        assert not kwargs.get("shell")
        return SimpleNamespace(returncode=0, stdout='{"answer":"ok"}')

    monkeypatch.setattr(center.subprocess, "run", capture)
    assert center.display(center.invoke(tmp_path, "ask", "--", "--model=not-an-option")) == "ok"


def test_source_labels():
    hit = dict(item=7, title="Example", section=3, kind="original", excerpt="Sample", url="example")
    text = center.display(dict(answer="Answer", citations=[hit]))
    assert "Answer" in text and "#7" in text and "§ 3" in text and "Sample" in text
