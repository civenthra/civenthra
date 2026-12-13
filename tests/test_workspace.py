import pytest

from civenthra.workspace import Records, media_path


def test_private_journal(tmp_path):
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"fixture")
    store = Records(tmp_path / "private")
    store.log("第一天", video)
    store.log("SECOND")
    reopened = Records(tmp_path / "private")
    assert reopened.notes("第一")[0][2] == str(video)
    assert reopened.notes("second")[0][1] == "SECOND"
    assert list((tmp_path / "private").iterdir()) == [store.file]
    video.unlink()
    with pytest.raises(ValueError):
        media_path(reopened.notes("第一")[0][2])
    assert len(store.notes()) == 2


def test_bad_inputs(tmp_path):
    store = Records(tmp_path)
    for path in ("", "https://example.org/a.mp4", "../other.mp4", str(store.file)):
        with pytest.raises(ValueError):
            store.log("", path)
    for number in ("-1", "NaN", "inf", "oops"):
        with pytest.raises(ValueError):
            store.count("paper", "kg", number, 5)
    assert not store.notes() and not store.supplies()


def test_stock_history(tmp_path):
    store = Records(tmp_path)
    store.count("paper", "kg", 10, 3)
    store.count("paper", "box", 2, 1)
    store.count("paper", "kg", 1, 3)
    assert [r[2:] for r in store.supplies()] == [("kg", 1, 3), ("box", 2, 1)]
    assert len(store.supplies(True)) == 3


def test_checklist_persistence(tmp_path):
    store = Records(tmp_path)
    for _ in range(2):
        store.mark("2026-12-13", 1, True)
    assert Records(tmp_path).completed("2026-12-13") == {1}
    assert not store.completed("2026-12-14")
    store.mark("2026-12-13", 1, False)
    assert not store.completed("2026-12-13")
