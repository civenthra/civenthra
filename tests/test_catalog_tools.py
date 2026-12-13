"""Synthetic catalog, approvals and file transfers. No online services."""
import io
from contextlib import closing

import pytest

from civenthra import bulk, catalog_tools as tools, discovery, transfer
from civenthra.collect import CollectionError


def test_catalog_preview_is_offline_and_fixed(tmp_path):
    assert tools.plan("检索 光学", tmp_path) is None
    for question in ("采集目录 https://example.com", "采集目录 ../a", "采集目录 --stem",
                     "下载已复核书目", "重试已复核下载"):
        with pytest.raises(ValueError):
            tools.plan(question, tmp_path)
    preview = tools.plan("采集目录 光学", tmp_path)
    assert all(word in preview["summary"] for word in ("OpenAlex", "光学", "10", "catalog.sqlite3", "额度"))
    assert not list(tmp_path.iterdir())


def test_catalog_review_interrupt_retry_and_replay(tmp_path, monkeypatch):
    monkeypatch.setattr(bulk.time, "sleep", lambda _: None)
    pages, calls = [], []

    def page(source, query, cursor, size, profile):
        pages.append((source, query, cursor, size))
        return [dict(uid=str(i), title=f"Book {i}", author="A", year="1920", doi="",
                     landing_url=f"https://books.example/{i}", license="",
                     download_url=f"https://books.example/{i}.pdf") for i in range(10)], "next"

    def response(request, timeout):
        calls.append(request.full_url)
        if len(calls) == 4:
            raise KeyboardInterrupt
        if len(calls) in (6, 7, 11):
            raise CollectionError("publisher unavailable")
        body = io.BytesIO(b"%PDF-1.4\nsynthetic\n%%EOF")
        body.headers = {"Content-Type": "application/pdf"}
        body.geturl = lambda: request.full_url
        return body

    monkeypatch.setattr(discovery, "page", page)
    monkeypatch.setattr(transfer, "_public_response", response)
    task = tools.plan("采集目录 光学", tmp_path)
    assert "10 条" in tools._run(task, tmp_path)["summary"]
    # A completed one-page job must never contact the network on replay.
    assert "已有 10 条" in tools.execute(task, tmp_path)["summary"]
    assert pages == [("openalex", "光学", "", 10)]
    with pytest.raises(ValueError):
        tools.plan("下载已复核书目", tmp_path)
    root = tmp_path
    args = ["--workspace", str(root)]
    selected = tmp_path / "selected.jsonl"
    assert bulk.main([*args, "export", "--output", str(selected)]) == 0
    # Leave one record unapproved.
    selected.write_text("\n".join(selected.read_text(encoding="utf-8").splitlines()[:9]), encoding="utf-8")
    assert bulk.main([*args, "approve", str(selected), "--confirm-reviewed", "--basis", "open-license",
                      "--reviewer", "tester", "--territory", "US", "--allow-host", "books.example"]) == 0
    preview = tools.plan("下载已复核书目", tmp_path)
    assert len(preview["hashes"]) == 9
    with closing(bulk.connect(root)) as db, db:
        db.execute("UPDATE items SET state='ready' WHERE uid='8'")
    with pytest.raises(ValueError, match="变化"):
        tools._run(preview, tmp_path)
    assert not calls
    with closing(bulk.connect(root)) as db, db:
        db.execute("UPDATE items SET state='approved' WHERE uid='8'")
    with pytest.raises(KeyboardInterrupt):
        tools._run(preview, tmp_path)
    with pytest.raises(ValueError, match="变化"):
        tools._run(preview, tmp_path)
    remaining = tools.plan("下载已复核书目", tmp_path)
    assert len(remaining["hashes"]) == 6
    assert "成功 4 条，失败 2 条" in tools._run(remaining, tmp_path)["summary"]
    retry = tools.plan("重试已复核下载", tmp_path)
    assert "成功 1 条，失败 1 条" in tools._run(retry, tmp_path)["summary"]
    assert calls[10] != calls[11]
    retry = tools.plan("重试已复核下载", tmp_path)
    assert "成功 1 条" in tools._run(retry, tmp_path)["summary"]
    with closing(bulk.connect(root)) as db:
        assert bulk.status(db)["states"] == {"ready": 1, "downloaded": 9}
    assert len(list(root.rglob("book.pdf"))) == 9
    assert len(calls) == 13
    assert "https://books.example/9.pdf" not in calls
    assert bulk.main([*args, "verify"]) == 0
