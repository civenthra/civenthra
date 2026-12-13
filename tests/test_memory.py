"""Synthetic private notes. No external APIs or real user content."""
import json
import os
from concurrent.futures import ThreadPoolExecutor

import pytest

from civenthra import memory


EXAMPLE = dict(left="排队观察", leftType="书籍", relation="涉及", right="规则", rightType="概念",
               label="示例书 §1", quote="先来先服务。\n按顺序等候。")
EMPTY = dict(items=[], nodes=0, links=0)


def save(store, **changes):
    return store.request(dict(op="save", confirmed=True, item={**EXAMPLE, **changes}))


def delete(store, row):
    return store.request(dict(op="delete", confirmed=True, id=row["id"], version=row["version"]))


def test_only_confirmed_creates_database(tmp_path):
    store = memory.Store(tmp_path)
    for op in ("list", "export", "rebuild"):
        assert store.request(dict(op=op)) == EMPTY
    for body in (
        dict(op="save", item=EXAMPLE), dict(op="save", confirmed=1, item=EXAMPLE),
        dict(op="save", confirmed=True, item=dict(EXAMPLE, id="a" * 32)),
        dict(op="delete", confirmed=False, id="a" * 32, version=1),
        dict(op="export", path="somewhere"), dict(op="delete", confirmed=True, id="a" * 32, version=1),
    ):
        with pytest.raises(ValueError):
            store.request(body)
    assert not list(tmp_path.iterdir())


def test_restart_correction_export_and_removal(tmp_path):
    store = memory.Store(tmp_path)
    first = save(store)["items"][0]
    assert first["version"] == 1 and first["quote"] == EXAMPLE["quote"]
    reopened = memory.Store(tmp_path)
    assert memory.Store(tmp_path / "other").request(dict(op="list")) == EMPTY
    pair = save(reopened, left="规则", label="另一本书", quote="另一段摘录")
    assert pair["nodes"] == 3 and pair["links"] == 2
    corrected = save(store, **dict(first, right="礼仪", quote="订正后的依据"))
    assert corrected["nodes"] == 4
    latest = next(i for i in corrected["items"] if i["id"] == first["id"])
    assert latest["version"] == 2
    with pytest.raises(ValueError):
        delete(reopened, first)
    for op in ("list", "export", "rebuild"):
        assert reopened.request(dict(op=op)) == corrected
    remaining = delete(reopened, latest)
    for op in ("list", "export", "rebuild"):
        result = store.request(dict(op=op))
        assert result == remaining and result["nodes"] == 2 and result["links"] == 1
        assert "订正后的依据" not in json.dumps(result, ensure_ascii=False)
    with pytest.raises(ValueError):
        save(store, **latest)
    assert delete(store, remaining["items"][0]) == EMPTY
    assert memory.Store(tmp_path).request(dict(op="rebuild")) == EMPTY


def test_concurrent_edit_only_one_wins(tmp_path):
    first = save(memory.Store(tmp_path))["items"][0]

    def update(value):
        try:
            return save(memory.Store(tmp_path), **dict(first, quote=value))
        except ValueError as exc:
            assert str(exc) == memory.CHANGED
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(update, ("证据甲", "证据乙")))
    assert results.count(None) == 1
    assert memory.Store(tmp_path).request(dict(op="list")) in results


@pytest.mark.parametrize("changes", [
    {"rightType": "文件"}, {"leftType": []}, {"left": " "}, {"quote": "a" * 4097},
    {"label": None}, {"relation": "\x00"}, {"version": True}, {"command": "write"},
    {"quote": "\ud800"},
])
def test_invalid_fields_before_write(tmp_path, changes):
    with pytest.raises(ValueError):
        save(memory.Store(tmp_path), **changes)
    assert not list(tmp_path.iterdir())


def test_limit_preserves_existing_records(tmp_path, monkeypatch):
    monkeypatch.setattr(memory, "MAX_LINKS", 1)
    store = memory.Store(tmp_path)
    first = save(store)
    with pytest.raises(ValueError, match="上限"):
        save(store, left="不能静默截断")
    assert store.request(dict(op="export")) == first
    assert save(store, **first["items"][0])["links"] == 1


def test_refuse_linked_database(tmp_path):
    store = memory.Store(tmp_path)
    folder = tmp_path / ".private"
    folder.mkdir()
    outside = tmp_path / "protected"
    outside.write_bytes(b"untouched")
    os.link(outside, folder / "knowledge.sqlite3")
    with pytest.raises(ValueError, match="不可用"):
        save(store)
    assert outside.read_bytes() == b"untouched"


def test_refuse_linked_folder(tmp_path):
    outside = tmp_path / "protected"
    outside.mkdir()
    try:
        (tmp_path / ".private").symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("Folder symlinks unavailable")
    with pytest.raises(ValueError, match="不可用"):
        save(memory.Store(tmp_path))
    assert not list(outside.iterdir())
