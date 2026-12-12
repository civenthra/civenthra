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
    cli("export", "--state", "downloaded", "--output", exported)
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
