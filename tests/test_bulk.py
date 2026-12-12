"""Exercise the public CLI without contacting a catalog or a file host."""
import io
import json
from pathlib import Path

import pytest

from civenthra import bulk, discovery, transfer
from civenthra.collect import CollectionError


def sample(i, source="ia"):
    return dict(uid=str(i), title=f"Title {i}", author="Author", year="1920", doi="",
                landing_url=f"https://books.example/{i}", license="",
                download_url="" if source == "ia" else f"https://books.example/{i}.pdf")


@pytest.fixture
def cli(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(bulk.time, "sleep", lambda _: None)
    def run(*args, code=0):
        assert bulk.main(["--workspace", str(tmp_path), *map(str, args)]) == code
        return json.loads(capsys.readouterr().out)
    return run


def test_stem_100k_restart_and_cross_batch_dedup(cli, monkeypatch, tmp_path):
    assert bulk.SEEDS.read_bytes() == (Path(__file__).parents[1] / "docs/stem_seeds.json").read_bytes()
    assert len(json.loads(bulk.SEEDS.read_text(encoding="utf-8"))["seeds"]) == 803
    calls = []
    def page(source, query, cursor, size, profile):
        number = len(calls)
        calls.append((query, cursor))
        # 1000 pages, then 1 replayed page from a different topic.
        start = number % 1000 * size
        return [sample(start + n) for n in range(size)], str(int(cursor or "1") + 1)
    monkeypatch.setattr(discovery, "page", page)
    args = ["harvest", "--source", "ia", "--stem", "--pages-per-query", 2]
    assert cli(*args)["records"] == 100
    result = cli(*args, "--max-pages", 1000)
    assert calls[1] == (calls[0][0], "2")
    assert result["pages"] == 1001
    assert result["records"] == result["edition_groups"] == 100000
    assert result["states"] == {"pending": 100000}
    with bulk.closing(bulk.connect(tmp_path)) as db:
        assert db.execute("SELECT count(*) FROM jobs").fetchone()[0] == 803
        assert db.execute("SELECT count(*) FROM hits").fetchone()[0] == 100100


def test_stop_on_quota_and_resume_same_cursor(cli, monkeypatch):
    calls = []
    def page(source, query, cursor, size, profile):
        calls.append(cursor)
        if len(calls) == 1:
            return [sample(1)], "2"
        if len(calls) <= 4:
            raise discovery.TransientError("quota")
        return [sample(2)], None
    monkeypatch.setattr(discovery, "page", page)
    args = ["harvest", "--source", "ia", "--query", "test", "--max-pages", 5]
    with pytest.raises(SystemExit):
        cli(*args)
    assert cli(*args)["records"] == 2
    assert cli(*args)["pages_committed"] == 0
    assert calls == ["", "2", "2", "2", "2"]


def test_full_flow_selection_integrity_and_retry(cli, monkeypatch, tmp_path):
    urls = []
    def resolve(uid):
        if uid == "2":
            raise CollectionError("restricted")
        return {"download_url": f"https://archive.org/download/{uid}/text.txt"}
    def response(request, timeout):
        urls.append(request.full_url)
        body = io.BytesIO(b"sample text")
        body.headers = {}
        body.geturl = lambda: request.full_url
        return body
    monkeypatch.setattr(transfer, "_public_response", response)
    monkeypatch.setattr(discovery, "page", lambda *a: ([sample(1), sample(2)], None))
    monkeypatch.setattr(discovery, "resolve_ia", resolve)
    cli("harvest", "--source", "ia", "--query", "mathematics")
    assert cli("resolve", code=1)["states"] == {"ready": 1, "unresolved": 1}
    assert cli("resolve", "--retry", code=1)["failed_this_run"] == 1
    assert cli("fetch")["succeeded"] == 0
    selected = tmp_path / "r.jsonl"
    cli("export", "--output", selected)
    original = selected.read_text(encoding="utf-8")
    approve = ["approve", selected, "--basis", "public-domain", "--territory", "US",
               "--reviewer", "reader", "--confirm-reviewed"]
    selected.write_text(original + original, encoding="utf-8")
    with pytest.raises(SystemExit):
        cli(*approve)
    assert cli("status")["states"]["ready"] == 1  # whole batch rolled back
    selected.write_text(original.replace("text.txt", "changed.txt"), encoding="utf-8")
    with pytest.raises(SystemExit):
        cli(*approve)
    selected.write_text(original, encoding="utf-8")
    assert cli(*approve)["approved"] == 1
    assert cli("fetch")["unique_files"] == 1
    assert cli("fetch")["succeeded"] == 0
    assert len(urls) == 1
    exported = tmp_path / "downloaded.jsonl"
    cli("export", "--state", "downloaded", "--quality", "--output", exported)
    assert "short_text" in json.loads(exported.read_text())["quality"]["flags"]
    assert cli("review", exported, "--output", tmp_path / "review.html")["rows"] == 1
    assert cli("verify")["checked"] == 1
    assert cli("admit", exported, "--confirm-reviewed")["states"]["admitted"] == 1
    Path(json.loads(exported.read_text(encoding="utf-8"))["path"]).write_bytes(b"modified")
    assert cli("verify", code=1)["failed_this_run"] == 1


def test_cross_source_edition_grouping_does_not_destroy_copies(cli, monkeypatch, tmp_path):
    def page(source, *args):
        r = sample(1, source)
        r["doi"] = "https://doi.org/10.1234/ABC" if source == "ia" else "10.1234/abc"
        return [r], None
    monkeypatch.setattr(discovery, "page", page)
    cli("harvest", "--source", "ia", "--query", "test")
    s = cli("harvest", "--source", "openalex", "--query", "test")
    assert s["records"] == 2 and s["edition_groups"] == 1
    assert cli("export", "--state", "all", "--unique", "--output", tmp_path / "u.jsonl")["exported"] == 1
    selected = tmp_path / "oa.jsonl"
    cli("export", "--output", selected)
    args = ["approve", selected, "--basis", "open-license", "--territory", "CN",
            "--reviewer", "reader", "--confirm-reviewed"]
    with pytest.raises(SystemExit):
        cli(*args)
    assert cli(*args, "--allow-host", "books.example")["approved"] == 1


def test_bad_query_isolated_and_resumable(cli, monkeypatch):
    calls = []
    def page(source, query, *_):
        calls.append(query)
        if query == "bad":
            raise CollectionError("invalid metadata page")
        return [sample(5)], None
    monkeypatch.setattr(discovery, "page", page)
    args = ["harvest", "--source", "ia", "--query", "bad", "--query", "good"]
    assert cli(*args, code=1)["blocked_queries"] == 1
    assert cli(*args)["records"] == 1
    assert calls == ["bad", "good"]
    monkeypatch.setattr(discovery, "page", lambda *a: ([sample(6)], None))
    assert cli(*args)["blocked_queries"] == 0


def test_retry_rotation_and_empty_verification(cli, monkeypatch):
    monkeypatch.setattr(discovery, "page", lambda *a: ([sample(i) for i in range(3)], None))
    cli("harvest", "--source", "ia", "--query", "test")
    calls = []
    def refuse(uid):
        calls.append(uid)
        raise CollectionError("unavailable")
    monkeypatch.setattr(discovery, "resolve_ia", refuse)
    cli("resolve", code=1)
    for _ in range(3):
        cli("resolve", "--retry", "--limit", 1, code=1)
    assert calls == ["0", "1", "2"] * 2
    assert cli("verify", code=1)["checked"] == 0


def test_new_link_refresh_and_export_cursor(cli, monkeypatch, tmp_path):
    def page(source, query, *_):
        if query == "a":
            return [sample(1)], None
        return [sample(1, source), sample(2, source)], None
    monkeypatch.setattr(discovery, "page", page)
    args = ["harvest", "--source", "openalex"]
    assert cli(*args, "--query", "a")["states"] == {"no_pdf": 1}
    assert cli(*args, "--query", "b")["states"] == {"ready": 2}
    a, b = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
    result = cli("export", "--limit", 1, "--output", a)
    cli("export", "--after-id", result["last_id"], "--limit", 1, "--output", b)
    assert [json.loads(f.read_text(encoding="utf-8"))["record"]["uid"] for f in (a, b)] == ["1", "2"]


def test_verify_missing_workspace_never_creates_empty_db(tmp_path):
    with pytest.raises(SystemExit):
        bulk.main(["--workspace", str(tmp_path / "missing"), "verify"])
    assert not (tmp_path / "missing").exists()

def test_switch_only_to_known_pdf_reopens_review(cli, monkeypatch, tmp_path):
    location = {"download_url": "https://other.example/file.pdf", "license": "cc-by",
                "landing_url": "https://other.example/file"}
    first = dict(sample(1, "openalex"), alternatives=[location])
    monkeypatch.setattr(discovery, "page", lambda *a: ([first], None))
    cli("harvest", "--source", "openalex", "--query", "test")
    file = tmp_path / "select.jsonl"
    cli("export", "--alternatives", "--output", file)
    entry = json.loads(file.read_text())
    assert entry["alternatives"][0]["download_url"] == location["download_url"]
    with pytest.raises(SystemExit):
        cli("switch", "1", "--url", "https://unlisted.example/file.pdf")
    cli("switch", "1", "--url", location["download_url"])
    with pytest.raises(SystemExit):
        cli("approve", file, "--confirm-reviewed", "--basis", "open-license",
            "--reviewer", "tester", "--territory", "US", "--allow-host", "books.example")
    assert cli("fetch")["succeeded"] == 0
    assert cli("status")["states"] == {"ready": 1}


def test_fallback_limits_and_storage_guard(cli, monkeypatch, tmp_path):
    items = [dict(sample(i, "openalex"), doi="10.1000/test" if i != 2 else "") for i in range(1, 5)]
    monkeypatch.setattr(discovery, "page", lambda *a: (items, None))
    cli("harvest", "--source", "openalex", "--query", "test")
    export = tmp_path / "books.jsonl"
    cli("export", "--output", export)
    cli("approve", export, "--confirm-reviewed", "--basis", "open-license",
        "--reviewer", "tester", "--territory", "US", "--allow-host", "books.example")
    calls = []
    def fake(record, review, root, max_bytes):
        calls.append(record["uid"])
        if record["uid"] == "1":
            raise CollectionError("unavailable")
        return dict(sha256="mock", path="mock")
    monkeypatch.setattr(transfer, "fetch", fake)
    with pytest.raises(SystemExit):
        cli("fetch", "--reserve-mib", 2147483647)
    assert not calls
    assert cli("fetch", "--fallback", "--limit", 2, code=1)["succeeded"] == 1
    assert calls == ["1", "3"]
    assert cli("fetch", "--fallback")["succeeded"] == 1
    assert calls == ["1", "3", "2"]


def test_pacing_recovers_after_service_failures(monkeypatch):
    waits = []
    def page(source):
        if not waits:
            raise discovery.TransientError("rate limited", 7)
        return source
    monkeypatch.setattr(bulk, "_delays", {})
    monkeypatch.setattr(bulk.time, "sleep", waits.append)
    monkeypatch.setattr(discovery, "page", page)
    assert bulk.request(page, "ia") == "ia"
    assert bulk.request(page, "openalex") == "openalex"
    assert waits == [7, 4, 3, 2]
