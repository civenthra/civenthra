"""Offline collection through admission, search, translation recovery and export."""
from contextlib import closing
import io
import json

import pytest

from civenthra import bulk, discovery, library, transfer, translate
from civenthra.collect import CollectionError


@pytest.fixture
def catalog(tmp_path, monkeypatch, capsys):
    def call(*args, code=0, cli=library):
        assert cli.main(["--workspace", str(tmp_path), *map(str, args)]) == code
        return json.loads(capsys.readouterr().out)

    def response(request, timeout):
        stream = io.BytesIO(b"Chapter 1\nSolar orbit\nChapter 2\nLunar cycle\n")
        stream.headers = {}
        stream.geturl = lambda: request.full_url
        return stream

    item = dict(uid="example", title="Example", author="", year="", doi="", license="",
                landing_url="https://archive.org/details/example", download_url="")
    monkeypatch.setattr(discovery, "page", lambda *a: ([item], None))
    monkeypatch.setattr(discovery, "resolve_ia", lambda _: {"download_url": "https://archive.org/download/example/a.txt"})
    monkeypatch.setattr(transfer, "_public_response", response)
    monkeypatch.setattr(bulk.time, "sleep", lambda _: None)
    selected = tmp_path / "selected.jsonl"
    checked = tmp_path / "checked.jsonl"
    call("harvest", "--source", "ia", "--query", "test", cli=bulk)
    call("resolve", cli=bulk)
    call("export", "--output", selected, cli=bulk)
    call("approve", selected, "--territory", "US", "--reviewer", "test",
         "--basis", "open-license", "--confirm-reviewed", cli=bulk)
    call("fetch", cli=bulk)
    assert call("sync")["indexed"] == 0
    call("export", "--state", "downloaded", "--output", checked, cli=bulk)
    call("admit", checked, "--confirm-reviewed", cli=bulk)
    assert call("sync")["indexed"] == 1
    return call


def test_incremental_index_and_rollback(catalog, tmp_path, monkeypatch):
    assert catalog("sync")["indexed"] == 0
    assert catalog("list")["books"][0]["chapters"] == 2
    hit = catalog("search", "Lunar")["hits"][0]
    assert hit["kind"] == "original" and hit["section"] == 2 and hit["uid"] == "example"
    assert len(hit["sha256"]) == 64

    def broken(*args, **kwargs):
        yield "chapter", "partial update"
        raise ValueError("failed extraction")
    monkeypatch.setattr(library.extract, "iter_chapters", broken)
    assert catalog("sync", "--item", 1, "--rebuild", code=1)["failed"] == 1
    assert catalog("search", "partial")["hits"] == []
    assert catalog("search", "Lunar")["hits"] == [hit]
    next(tmp_path.rglob("book.txt")).write_bytes(b"altered")
    with pytest.raises(SystemExit):
        catalog("export", "--item", 1, "--output", tmp_path / "out.jsonl")


def test_translation_checkpoint_and_separate_provenance(catalog, monkeypatch, tmp_path):
    calls = []
    def fake(text, **kwargs):
        calls.append(text)
        if len(calls) == 2:
            raise CollectionError("offline fixture interruption")
        return "太阳轨道" if "Solar" in text else "月相周期"
    monkeypatch.setattr(translate, "translate_chapter", fake)
    options = ["--item", 1, "--target", "zh-CN", "--model", "test"]
    with pytest.raises(SystemExit):
        catalog("translate", *options, "--confirm-permission")
    target = tmp_path / "result.jsonl"
    with pytest.raises(SystemExit):
        catalog("export", *options, "--output", target)
    assert not target.exists()
    assert catalog("translate", *options, "--confirm-permission")["translated"] == 1
    assert catalog("translate", *options, "--confirm-permission")["translated"] == 0
    assert len(calls) == 3 and calls[1] == calls[2]
    assert catalog("search", "月相")["hits"][0]["kind"] == "machine_translation"
    assert catalog("search", "Solar")["hits"][0]["kind"] == "original"
    assert catalog("export", *options, "--output", target)["exported"] == 2
    assert [json.loads(s)["text"] for s in target.read_text(encoding="utf-8").splitlines()] == ["太阳轨道", "月相周期"]
    assert catalog("sync", "--item", 1, "--rebuild")["indexed"] == 1
    assert not catalog("search", "月相")["hits"]


def test_library_ask_and_graph(catalog, tmp_path):
    response = catalog("ask", "What is the lunar cycle?")
    assert response["mode"] == "extractive"
    first = response["citations"][0]
    assert first["section"] == 2 and "Lunar cycle" in first["quote"]
    assert first["kind"] == "original" and first["topics"] == ["test"]
    assert catalog("ask", "不存在的词汇")["mode"] == "no_evidence"
    assert catalog("graph", "--item", 1)
    next(tmp_path.rglob("book.txt")).write_bytes(b"changed")
    with pytest.raises(SystemExit):
        catalog("ask", "Lunar cycle")


def test_search_legacy_schema_with_topic_provenance(catalog):
    hit = catalog("search", "solar")["hits"][0]
    assert hit["author"] == "" and hit["topics"] == ["test"]
    assert catalog("ask", "Solar", "--item", 99)["citations"] == []


def test_conversation_uses_verified_original(catalog, tmp_path):
    from civenthra.conversation import retrieve

    label, quote = retrieve(tmp_path, "Lunar", 0)[0]
    assert "§ 2" in label and "Lunar cycle" in quote
    next(tmp_path.rglob("book.txt")).write_bytes(b"changed")
    with pytest.raises(CollectionError):
        retrieve(tmp_path, "Lunar", 0)


def test_search_prefers_contiguous_tokens_without_losing_other_matches(catalog, tmp_path):
    with closing(bulk.connect(tmp_path)) as db, db:
        library.add(db, 1, 3, "", "green star " * 12)
        library.add(db, 1, 4, "", "green star green " + "space " * 120)
        library.add(db, 1, 5, "", "green star")
        library.add(db, 1, 6, "", "star green green " + "space " * 60)
    query = "star green green"
    assert catalog("search", query, "--limit", 1)["hits"][0]["section"] == 6
    rows = catalog("search", query, "--item", 1)["hits"]
    assert sorted(row["section"] for row in rows) == [3, 4, 5, 6]
    assert catalog("search", query, "--item", 99)["hits"] == []
