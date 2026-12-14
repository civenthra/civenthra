"""Collect anonymous task outcomes, never issue release approval."""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path


TASKS = {
    "zh-CN": (
        "首装与演示", "采集与入库", "对话与查证", "翻译与导出", "课程与视频",
        "日志与隐私", "盘点与清单", "模型与费用", "删除与恢复", "断网与迁移",
    ),
    "en": (
        "Setup and demo", "Collection and admission", "Chat and citations",
        "Translation and export", "Courses and video", "Journal privacy",
        "Inventory and checklists", "Models and costs", "Deletion and recovery",
        "Offline migration",
    ),
}
SLOTS = ("P01", "P02", "P03", "P04", "P05")
ROLES = ("beginner", "teacher", "curator")
OUTCOMES = ("independent", "assisted", "failed")


def template(path, locale):
    """Preallocate slots without assuming anyone participated."""
    with path.open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["slot", "role", *TASKS[locale]])
        for slot in SLOTS:
            writer.writerow([slot, "", *[""] * len(TASKS[locale])])


def check(path, locale):
    tasks = TASKS[locale]
    roles = Counter()
    results = {task: Counter() for task in tasks}
    seen = set()
    participants = 0
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.reader(stream, strict=True)
        if next(rows, None) != ["slot", "role", *tasks]:
            raise ValueError("unexpected header")
        for row in rows:
            if len(row) != len(tasks) + 2:
                raise ValueError("wrong column count")
            slot, role, *answers = row
            if slot not in SLOTS or slot in seen or (role and role not in ROLES):
                raise ValueError("invalid slot or role")
            seen.add(slot)
            if role and any(answers):
                roles[role] += 1
                participants += 1
            for task, answer in zip(tasks, answers):
                if answer and answer not in OUTCOMES:
                    raise ValueError("invalid task result")
                if answer:
                    results[task][answer] += 1

    counts = {}
    for task, values in results.items():
        missing = len(SLOTS) - sum(values.values())
        counts[task] = {key: values[key] for key in OUTCOMES}
        counts[task].update(missing=missing, threshold_met=values["independent"] >= 4)
    missing_roles = [role for role in ROLES if not roles[role]]
    complete = participants == len(SLOTS) and all(not c["missing"] for c in counts.values())
    met = complete and not missing_roles and all(c["threshold_met"] for c in counts.values())
    return dict(locale=locale, participants_with_role_and_results=participants,
                missing_roles=missing_roles, tasks=counts, complete=complete,
                numeric_criteria_met=met, release_approval="not_assessed")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, epilog=(
        "Explain the scope to each participant first. Do not record personal details. "
        "Roles: beginner, teacher, curator. Outcomes: independent, assisted, failed. "
        "Leave untested cells blank. See ROADMAP.md for task criteria."))
    parser.add_argument("action", choices=("template", "check"))
    parser.add_argument("path", type=Path)
    parser.add_argument("--locale", choices=TASKS, required=True)
    args = parser.parse_args(argv)
    try:
        if args.action == "template":
            template(args.path, args.locale)
            return 0
        report = check(args.path, args.locale)
    except (OSError, ValueError, csv.Error):
        parser.error("Check file access, unused output path, locale, slots and allowed codes.")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["numeric_criteria_met"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
