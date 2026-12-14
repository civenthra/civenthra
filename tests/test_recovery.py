"""Exercise recovery against disposable study data, never a user's workspace."""
import json
import os
import sqlite3
from contextlib import closing
from types import SimpleNamespace

import pytest

from civenthra import memory, progress, recovery
from test_memory import save


@pytest.fixture
def source(tmp_path):
    workspace = tmp_path / "original"
    save(memory.Store(workspace))
    return workspace


def test_round_trip_only_study_records(source, tmp_path):
    snapshot, target = tmp_path / "snapshot", tmp_path / "restored"
    private = source / ".private"
    (private / "unrelated.wav").touch()
    (source / "catalog.sqlite3").touch()
    demo = dict(item=0, section=1)
    lesson = progress.request(source, dict(op="open", **demo))
    progress.request(source, dict(op="answer", **demo, confirmed=True, version=0,
                                  fingerprint=lesson["fingerprint"], index=0, answer="最后"))
    manifest = recovery.backup(source, snapshot)
    assert set(manifest["files"]) == {"knowledge.sqlite3", "classroom.sqlite3"}
    assert {p.name for p in snapshot.iterdir()} == set(manifest["files"]) | {"manifest.json"}
    assert recovery.verify(snapshot) == recovery.restore(snapshot, target) == manifest
    for name, digest in manifest["files"].items():
        assert recovery.file_sha256(target / ".private" / name) == digest
    assert memory.Store(target).request(dict(op="list")) == memory.Store(source).request(dict(op="list"))
    assert progress.request(target, dict(op="open", **demo))["completed"] == [0]
    with pytest.raises(ValueError):
        recovery.backup(source, snapshot)
    with pytest.raises(ValueError):
        recovery.restore(snapshot, target)
    with pytest.raises(ValueError):
        recovery.restore(snapshot, snapshot / "nested")
    assert recovery.verify(snapshot) == manifest


def test_committed_wal_is_included(source, tmp_path):
    snapshot = tmp_path / "snapshot"
    with closing(sqlite3.connect(memory.private_database(source))) as db:
        assert db.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"
        save(memory.Store(source), right="另一个概念")
        recovery.backup(source, snapshot)
    target = tmp_path / "restored"
    recovery.restore(snapshot, target)
    assert memory.Store(target).request(dict(op="list"))["links"] == 2


@pytest.mark.parametrize("fault", ["tamper", "schema", "extra", "manifest", "missing", "hardlink"])
def test_reject_bad_snapshots(source, tmp_path, fault):
    snapshot = tmp_path / "backup"
    record = recovery.backup(source, snapshot)
    path = snapshot / "knowledge.sqlite3"
    if fault == "tamper":
        path.write_bytes(b"partial")
    elif fault == "schema":
        with closing(sqlite3.connect(path)) as db:
            db.execute("DROP TABLE links")
        record["files"][path.name] = recovery.file_sha256(path)
        (snapshot / "manifest.json").write_text(json.dumps(record), encoding="utf8")
    elif fault == "extra":
        (snapshot / "knowledge.sqlite3-wal").touch()
    elif fault == "manifest":
        (snapshot / "manifest.json").write_text('{"schema":1,"files":{"../outside":"x"}}', encoding="utf8")
    elif fault == "missing":
        path.unlink()
    else:
        os.link(path, tmp_path / "alias")
    target = tmp_path / "target"
    with pytest.raises(ValueError):
        recovery.restore(snapshot, target)
    assert not target.exists()


def test_storage_failure_and_interrupt_never_publish(source, tmp_path, monkeypatch):
    snapshot, target = tmp_path / "snapshot", tmp_path / "restored"
    original = memory.Store(source).request(dict(op="list"))
    with monkeypatch.context() as patch:
        patch.setattr(recovery.shutil, "disk_usage", lambda _: SimpleNamespace(free=0))
        with pytest.raises(ValueError, match="空间"):
            recovery.backup(source, snapshot)
        assert not snapshot.exists()
    recovery.backup(source, snapshot)

    def interrupt(src, dst):
        dst.write_bytes(b"incomplete")
        raise KeyboardInterrupt

    monkeypatch.setattr(recovery.shutil, "copyfile", interrupt)
    with pytest.raises(KeyboardInterrupt):
        recovery.restore(snapshot, target)
    assert not target.exists()
    assert set(tmp_path.iterdir()) == {source, snapshot}
    assert original == memory.Store(source).request(dict(op="list"))
    recovery.verify(snapshot)


def test_empty_or_linked_input(tmp_path, source):
    dest = tmp_path / "snapshot"
    with pytest.raises(ValueError):
        recovery.backup(tmp_path / "empty", dest)
    os.link(memory.private_database(source), tmp_path / "alias")
    with pytest.raises(ValueError):
        recovery.backup(source, dest)
    assert not dest.exists()


def test_life_opt_in_and_legacy_migration(source, tmp_path):
    from civenthra import drill, workspace

    desktop = tmp_path / "desktop"
    old = workspace.Records(desktop)
    old.log("合成观察")
    old.count("纸", "张", 3, 4)
    old.count("纸", "包", 2, 1)
    old.mark("2026-12-14", 1, True)
    snapshot, new = tmp_path / "move", tmp_path / "new"
    drill.main(["backup", str(source), str(snapshot), "--desktop-folder", str(desktop)])
    drill.main(["verify", str(snapshot)])
    drill.main(["restore", str(snapshot), str(new)])
    copied = workspace.Records(new / ".private")
    assert old.notes() == copied.notes()
    assert old.supplies() == copied.supplies() and len(old.supplies()) == 2
    assert copied.completed("2026-12-14") == {1}
    assert copied.completed("2026-12-15") == set()
    assert recovery.LIFE not in recovery.backup(new, tmp_path / "ordinary")["files"]
    assert recovery.LIFE in recovery.backup(new, tmp_path / "all", include_life=True)["files"]
    with pytest.raises(ValueError):
        recovery.backup(new, tmp_path / "merge", desktop=desktop)
    assert not (tmp_path / "merge").exists()
