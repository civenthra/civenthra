"""Exercise the synthetic benchmark without a user workspace or network."""
import json

import pytest

from civenthra import benchmark


def test_mixed_queries_use_temporary_catalog(tmp_path, monkeypatch):
    monkeypatch.setattr(benchmark.tempfile, "tempdir", str(tmp_path))
    result = benchmark.run(24)
    assert result["records"] == 24
    assert result["queries"] == 80
    assert result["failures"] == 0
    assert result["database_bytes"] > 0
    assert result["index_seconds"] >= 0
    assert 0 <= result["p50_ms"] <= result["p95_ms"]
    assert not list(tmp_path.iterdir())


def test_misses_fail_command(monkeypatch, capsys):
    monkeypatch.setattr(benchmark.library, "search", lambda db, args: {"hits": []})
    assert benchmark.main(["--sizes", "1000"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["results"][0]["failures"] == 80


def test_bounded_sizes():
    with pytest.raises(SystemExit) as error:
        benchmark.main(["--sizes", "100001"])
    assert error.value.code == 2
