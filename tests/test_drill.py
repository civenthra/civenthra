"""Bounded offline rehearsal with a fake clock for long-run scheduling."""
import io
import json
from types import SimpleNamespace

import pytest

from civenthra import drill


def test_report_and_local_mode(tmp_path, monkeypatch):
    calls = []

    def reply(request):
        assert drill.airgap.engaged()
        calls.append(request)
        return "测试回答"

    monkeypatch.setattr(drill.models, "generate", reply)
    path = tmp_path / "run.jsonl"
    drill.main(["check", "--report", str(path)])
    records = [json.loads(line) for line in path.read_text("utf8").splitlines()]
    assert not calls and records[1]["model"] == "not-tested"
    assert records[1]["recovery"] == "pass" and records[1]["captions"] == 6
    assert records[-1]["physical_isolation"] == "unverified"
    with pytest.raises(SystemExit):
        drill.main(["check", "--report", str(path)])
    assert drill.exercise(tmp_path / "local", "fixture")["model"] == "local-response"
    assert len(calls) == 1 and calls[0].provider == drill.models.LOCAL


def test_fake_clock_only(monkeypatch):
    clock = [0]
    def wait(seconds):
        clock[0] += seconds

    monkeypatch.setattr(drill, "time", SimpleNamespace(monotonic=lambda: clock[0], sleep=wait))
    monkeypatch.setattr(drill, "exercise", lambda *args: {})
    out = io.StringIO()
    drill.run(72, out)
    final = json.loads(out.getvalue().splitlines()[-1])
    assert final["cycles"] == 865 and final["elapsed_s"] == 72 * 3600
    assert final["physical_isolation"] == "unverified"
    drill.time.sleep = lambda seconds: wait(seconds + 200)
    with pytest.raises(RuntimeError, match="sampling gap"):
        drill.run(1, out)
    assert json.loads(out.getvalue().splitlines()[-1])["status"] == "failed"


def test_interrupted_report(monkeypatch):
    def interrupt(*args):
        raise KeyboardInterrupt
    monkeypatch.setattr(drill, "exercise", interrupt)
    out = io.StringIO()
    with pytest.raises(KeyboardInterrupt):
        drill.run(0, out)
    assert json.loads(out.getvalue().splitlines()[-1])["status"] == "interrupted"


def test_owned_temp_is_canonical(tmp_path, monkeypatch):
    from contextlib import nullcontext

    alias = tmp_path / "child" / ".."
    (tmp_path / "child").mkdir()
    monkeypatch.setattr(drill.tempfile, "TemporaryDirectory", lambda: nullcontext(str(alias)))
    roots = []

    def capture(root, *args):
        roots.append(root)
        return {}

    monkeypatch.setattr(drill, "exercise", capture)
    drill.run(0, io.StringIO())
    assert roots == [tmp_path.resolve()]
