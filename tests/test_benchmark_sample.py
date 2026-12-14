"""Only generated TXT files may be used as fixtures."""
import json

import pytest

from scripts import benchmark_sample as sample


def test_bounded_and_private(tmp_path, capsys):
    payload = b"confidential sample " * 2000
    (tmp_path / "source.txt").write_bytes(payload)
    (tmp_path / "copy.txt").write_bytes(payload[:sample.PREFIX] + b"different tail")
    (tmp_path / "small.txt").write_bytes(b"example")
    (tmp_path / "invalid.txt").write_bytes(b"\xff" * sample.PREFIX)
    (tmp_path / "skip.md").write_bytes(b"ignored word " * 3000)
    before = {p: p.read_bytes() for p in tmp_path.iterdir()}
    assert sample.main([str(tmp_path), "--limit", "2"]) == 1
    output = capsys.readouterr().out
    assert "confidential" not in output and "source" not in output and tmp_path.name not in output
    result = json.loads(output)
    assert result["samples"] == result["queries"] == 1
    assert result["top5_misses"] == result["below_top5"] == result["unmatched"] == 0
    assert 0 <= result["p50_ms"] <= result["p95_ms"]
    assert before == {p: p.read_bytes() for p in tmp_path.iterdir()}


def test_local_index(tmp_path, monkeypatch, capsys):
    (tmp_path / "text.txt").write_bytes("中文图书测试".encode() * 2000)
    args = [str(tmp_path), "--limit", "1"]
    assert sample.main(args) == 0
    monkeypatch.setattr(sample.library, "search", lambda *_: {"hits": []})
    assert sample.main(args) == 1
    assert json.loads(capsys.readouterr().out.splitlines()[-1])["top5_misses"] == 1


@pytest.mark.parametrize("limit", ["0", "101", "1"])
def test_no_sample_or_invalid_limit(tmp_path, limit, capsys):
    assert sample.main([str(tmp_path), "--limit", limit]) == 2
    assert tmp_path.name not in capsys.readouterr().out
