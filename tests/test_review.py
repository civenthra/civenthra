import json
import re

import pytest

from civenthra import review
from civenthra.collect import CollectionError


def sample():
    return {"state": "ready", "record": {"source": "ia", "uid": "book", "title": "原文 </script><img src=x>"},
            "topics": [{"label": "数学"}], "quality": {"flags": ["short"]},
            "alternatives": [{"source": "openalex", "uid": "W45"}]}


@pytest.mark.parametrize("lang", ["zh-CN", "en"])
def test_offline_data_roundtrip_and_no_markup_injection(tmp_path, lang):
    source, output = tmp_path / "in.jsonl", tmp_path / "page.html"
    line = json.dumps(sample(), ensure_ascii=False, separators=(", ", ": "))
    source.write_text(line + "\n", encoding="utf-8")
    assert review.write_review(source, output, lang=lang) == 1
    page = output.read_text(encoding="utf-8")
    assert f'<html lang="{lang}">' in page
    assert "default-src 'none'" in page
    assert "<img" not in page and ".innerHTML" not in page
    assert "fetch(" not in page and "<script src=" not in page
    payload = re.search(r'id="lines">(.*?)</script>', page).group(1)
    assert json.loads(payload) == [line]
    with pytest.raises(FileExistsError):
        review.write_review(source, output)


@pytest.mark.parametrize("data", ["", "not-json", "[]", '{"record": null}', '{"state": 1}'])
def test_bad_input_writes_nothing(tmp_path, data):
    source, output = tmp_path / "bad.jsonl", tmp_path / "page.html"
    source.write_text(data, encoding="utf-8")
    with pytest.raises(CollectionError):
        review.write_review(source, output)
    assert not output.exists()


def test_limits_and_locale(tmp_path, monkeypatch):
    source, output = tmp_path / "in.jsonl", tmp_path / "page.html"
    source.write_text((json.dumps(sample()) + "\n") * 2, encoding="utf-8")
    with pytest.raises(CollectionError):
        review.write_review(source, output, lang="invalid")
    monkeypatch.setattr(review, "MAX_ROWS", 1)
    with pytest.raises(CollectionError):
        review.write_review(source, output)
    monkeypatch.setattr(review, "MAX_BYTES", 1)
    with pytest.raises(CollectionError):
        review.write_review(source, output)
    assert not output.exists()
