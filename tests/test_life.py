"""Private workbench tabs share the desktop format, with explicit, isolated writes."""
import json
import sqlite3
from contextlib import closing

import pytest

from civenthra import life
from civenthra.workspace import Records

DAY = "2026-12-14"
COUNT = dict(op="count", name="纸", unit="张", amount=3, minimum=2, confirmed=True)
MARK = dict(op="mark", day=DAY, index=0, done=True, confirmed=True)


def view(root, tab, **kwargs):
    return life.request(root, dict(op="list", day=DAY, tab=tab) | kwargs)


def test_empty_views_do_not_create_databases(tmp_path):
    assert view(tmp_path, "journal") == {"notes": []}
    assert view(tmp_path, "stock") == {"supplies": []}
    rows = view(tmp_path, "tasks")["tasks"]
    assert rows and all(not task["done"] and task["detail"] for task in rows)
    assert not list(tmp_path.iterdir())


def test_journal_search_and_video_redaction(tmp_path):
    video = tmp_path / "private-name.mp4"
    video.write_bytes(b"fixture")
    Records(tmp_path / ".private").log("第一天", str(video))
    recorded = life.request(tmp_path, dict(op="log", note="  Second  ", confirmed=True))
    assert list(recorded) == ["notes"]
    assert recorded["notes"][0]["note"] == "Second"
    assert not recorded["notes"][0]["hasVideo"] and recorded["notes"][1]["hasVideo"]
    assert video.name not in json.dumps(recorded)
    assert view(tmp_path, "journal", term="second")["notes"] == recorded["notes"][:1]
    assert not view(tmp_path / "other", "journal")["notes"]


def test_units_and_dates_are_independent(tmp_path):
    life.request(tmp_path, COUNT)
    life.request(tmp_path, dict(COUNT, unit="包"))
    life.request(tmp_path, dict(COUNT, amount=0.5))
    snapshot = view(tmp_path, "stock")
    assert list(snapshot) == ["supplies"]
    assert [(r["unit"], r["amount"]) for r in snapshot["supplies"]] == [("张", 0.5), ("包", 3)]
    life.request(tmp_path, MARK)
    assert view(tmp_path, "tasks")["tasks"][0]["done"]
    assert not view(tmp_path, "tasks", day="2026-12-15")["tasks"][0]["done"]
    assert Records(tmp_path / ".private").completed(DAY) == {0}
    life.request(tmp_path, dict(MARK, done=False))
    assert not view(tmp_path, "tasks")["tasks"][0]["done"]


@pytest.mark.parametrize("body", [
    None, {}, dict(op="list", day="20261214", tab="tasks"),
    dict(op="list", day=DAY, tab="all"), dict(op="list", day=DAY, tab="journal", term=3),
    dict(op="log", confirmed=1, note="x"), dict(op="log", confirmed=True, note="  "),
    dict(op="log", note="x", confirmed=True, video="private.mp4"),
    dict(op="log", note="x" * 4001, confirmed=True), dict(COUNT, name=""),
    dict(COUNT, minimum=-1), dict(COUNT, minimum=True), dict(COUNT, amount=float("nan")),
    dict(COUNT, amount=float("inf")), dict(COUNT, amount=10**12 + 1),
    dict(COUNT, amount="3"), dict(COUNT, unit="a" * 31), dict(COUNT, confirmed=False),
    dict(MARK, day="2026-02-29"), dict(MARK, index=-1), dict(MARK, index=len(life.TASKS)),
    dict(MARK, index=True), dict(MARK, done=1), dict(MARK, model="local"),
])
def test_validation_precedes_write(tmp_path, body):
    with pytest.raises(ValueError):
        life.request(tmp_path, body)
    assert not list(tmp_path.iterdir())


def test_read_does_not_initialize_existing_database(tmp_path):
    folder = tmp_path / ".private"
    folder.mkdir()
    path = folder / "workspace.sqlite3"
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE unrelated (item)")
    before = path.read_bytes()
    with pytest.raises(ValueError):
        view(tmp_path, "stock")
    assert path.read_bytes() == before
