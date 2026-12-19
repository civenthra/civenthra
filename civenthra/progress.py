"""Local classroom progress. Store confirmed revisions and solved indices only."""
import json
import secrets
import sqlite3
from contextlib import closing

from . import classroom, memory, safety

BASE = {"op", "item", "section"}
WRITE = BASE | {"version", "fingerprint", "confirmed"}
LIMITS = {"goal": 500, "explanation": 4000, "question": 500, "review": 500}
STALE = "章节或进度已变化，请重新打开课程。"
INVALID = "请核对课堂请求与保存确认。"


def checked(value, limit):
    if not isinstance(value, str) or not value.strip() or len(value) > limit or "\x00" in value:
        raise ValueError(INVALID)
    value.encode("utf-8")
    if not safety.assess(value, [])["allowed"]:
        raise ValueError("请更换学习材料或输入内容。")
    return value.strip()


def read(db, key, count):
    row = db.execute("SELECT version, edits, completed FROM lessons WHERE course=?", (key,)).fetchone()
    if not row:
        return 0, {}, []
    version, edits, completed = row[0], json.loads(row[1]), json.loads(row[2])
    if (not isinstance(edits, dict) or set(edits) - LIMITS.keys()
            or not isinstance(completed, list)
            or any(type(i) is not int or not 0 <= i < count for i in completed)):
        raise ValueError("进度记录无效，请检查课堂数据库。")
    return version, {k: checked(v, LIMITS[k]) for k, v in edits.items()}, sorted(set(completed))


def request(workspace, body):
    op, item, section = body.get("op"), body.get("item"), body.get("section")
    if (type(item) is not int or not 0 <= item < 2**53 or type(section) is not int
            or not 1 <= section < 2**31 or (item == 0 and section not in (1, 2))):
        raise ValueError(INVALID)
    if op == "ask" and set(body) == BASE | {"fingerprint", "query"}:
        return classroom.followup(workspace, item, section, body["fingerprint"], body["query"])
    if op == "open":
        if set(body) != BASE:
            raise ValueError(INVALID)
    else:
        if (op not in ("answer", "edit", "reset") or body.get("confirmed") is not True
                or type(body.get("version")) is not int):
            raise ValueError(INVALID)
        extra = {"answer", "index"} if op == "answer" else set(LIMITS) if op == "edit" else set()
        if set(body) != WRITE | extra:
            raise ValueError(INVALID)
    course = classroom.build(workspace, item, section)
    count = len(course["exercises"])
    key = f'{item}:{section}:{course["fingerprint"]}'
    path = memory.private_database(workspace, "classroom.sqlite3")
    course.update(version=0, completed=[])
    if op == "open":
        if not path.exists():
            return course
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            version, edits, completed = read(db, key, count)
        return dict(course, **edits, version=version, completed=completed)
    if body["fingerprint"] != course["fingerprint"]:
        raise ValueError(STALE)
    if op == "edit":
        changes = {k: checked(body[k], limit) for k, limit in LIMITS.items()}
    if op == "answer":
        i = body["index"]
        if type(i) is not int or not 0 <= i < count:
            raise ValueError(INVALID)
        course["correct"] = checked(body["answer"], 500) == course["exercises"][i]["answer"].strip()
    if not path.exists() and (op == "reset" or body["version"] != 0):
        raise ValueError(STALE)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("PRAGMA secure_delete=ON")
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS lessons(
            course TEXT PRIMARY KEY, version INTEGER, edits TEXT, completed TEXT)""")
        version, edits, completed = read(db, key, count)
        if version != body["version"]:
            raise ValueError(STALE)
        if op == "reset":
            db.execute("DELETE FROM lessons WHERE course=?", (key,))
            return course
        if op == "edit":
            edits = {k: v for k, v in changes.items() if v != course[k]}
        elif course["correct"] and i not in completed:
            completed.append(i)
            completed.sort()
        else:
            return dict(course, **edits, version=version, completed=completed)
        version = secrets.randbelow(2**52) + 1
        db.execute("INSERT OR REPLACE INTO lessons VALUES(?,?,?,?)",
                   (key, version, json.dumps(edits), json.dumps(completed)))
        return dict(course, **edits, version=version, completed=completed)
