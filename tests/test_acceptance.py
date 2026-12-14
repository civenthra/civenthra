"""Synthetic results only. No user trials are asserted here."""
import csv
import json

import pytest

from civenthra import acceptance


def write(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        csv.writer(stream).writerows(rows)


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.reader(stream))


@pytest.mark.parametrize("locale", ["zh-CN", "en"])
def test_blank_slots_do_not_count(tmp_path, capsys, locale):
    path = tmp_path / "blank.csv"
    args = [str(path), "--locale", locale]
    assert acceptance.main(["template", *args]) == 0
    rows = read(path)
    assert len(rows) == 6 and all(row[1:] == [""] * 11 for row in rows[1:])
    assert acceptance.main(["check", *args]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["participants_with_role_and_results"] == 0
    assert len(report["missing_roles"]) == 3 and len(report["tasks"]) == 10
    assert all(t["missing"] == 5 for t in report["tasks"].values())
    with pytest.raises(SystemExit):
        acceptance.main(["template", *args])
    assert read(path) == rows


def test_threshold_requires_roles_and_evidence_for_each_task(tmp_path, capsys):
    path = tmp_path / "test.csv"
    acceptance.template(path, "en")
    rows = read(path)
    for i, row in enumerate(rows[1:]):
        row[1:] = [acceptance.ROLES[i % 3]] + ["independent"] * 10
    rows[-1][2:] = ["assisted"] * 10
    write(path, rows)
    assert acceptance.main(["check", str(path), "--locale", "en"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["numeric_criteria_met"] and report["release_approval"] == "not_assessed"
    rows[1][2] = "failed"
    write(path, rows)
    failed = acceptance.check(path, "en")
    assert failed["complete"] and not failed["numeric_criteria_met"]
    assert failed["tasks"]["Setup and demo"]["independent"] == 3
    rows[1][2] = "independent"
    rows[3][1] = "teacher"
    write(path, rows)
    missing = acceptance.check(path, "en")
    assert missing["missing_roles"] == ["curator"] and not missing["numeric_criteria_met"]
    write(path, rows[:-1])
    partial = acceptance.check(path, "en")
    assert not partial["complete"] and not partial["numeric_criteria_met"]


@pytest.mark.parametrize("bad", ["duplicate", "extra", "name", "outcome", "locale"])
def test_invalid_csv_is_not_echoed(tmp_path, capsys, bad):
    path = tmp_path / "invalid.csv"
    acceptance.template(path, "en")
    rows = read(path)
    if bad == "duplicate":
        rows[-1][0] = rows[1][0]
    elif bad == "extra":
        rows[1].append("private-marker")
    elif bad == "name":
        rows[1][1] = "private-marker"
    elif bad == "outcome":
        rows[1][-1] = "private-marker"
    write(path, rows)
    with pytest.raises(SystemExit) as exc:
        acceptance.main(["check", str(path), "--locale", "zh-CN" if bad == "locale" else "en"])
    assert exc.value.code == 2 and "private-marker" not in capsys.readouterr().err
