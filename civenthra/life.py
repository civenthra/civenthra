"""Explicit, local-only access to one private records tab at a time."""
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path

from .memory import private_database
from .workspace import Records, TASKS

WEB_GUIDANCE = {
    1: "在「我的书库」检索主题，核对回答的书名与章节。",
    2: "在「日志」写下观察、疑问和明日计划。",
}

INVALID = "请核对记录内容、日期和保存确认。"


class _Reader(Records):
    """Reuse the desktop read queries without initializing or changing a database."""

    def __init__(self, path):
        self.file = path

    def query(self, sql, *params):
        if not self.file.exists():
            return []
        with closing(sqlite3.connect(self.file.as_uri() + "?mode=ro", uri=True)) as db:
            db.execute("PRAGMA trusted_schema=OFF")
            return db.execute(sql, params).fetchall()


def _text(value, limit, *, optional=False):
    if not isinstance(value, str) or len(value) > limit or "\x00" in value:
        raise ValueError(INVALID)
    value.encode("utf-8")
    if not optional and not value.strip():
        raise ValueError(INVALID)
    return value.strip()


def _day(value):
    try:
        if isinstance(value, str) and date.fromisoformat(value).isoformat() == value:
            return value
    except ValueError:
        pass
    raise ValueError(INVALID)


def _view(store, tab, day, term=""):
    if tab == "journal":
        return dict(notes=[dict(stamp=stamp, note=note, hasVideo=bool(video))
                           for stamp, note, video in store.notes(term)])
    if tab == "stock":
        return dict(supplies=[dict(stamp=stamp, name=name, unit=unit, amount=amount, minimum=minimum)
                              for stamp, name, unit, amount, minimum in store.supplies()])
    if tab == "tasks":
        done = store.completed(day)
        return dict(tasks=[dict(title=row[0], detail=WEB_GUIDANCE.get(i, row[2]), done=i in done)
                           for i, row in enumerate(TASKS)])
    raise ValueError(INVALID)


def request(workspace: Path, body: dict) -> dict:
    try:
        if not isinstance(body, dict):
            raise ValueError(INVALID)
        path = private_database(workspace, "workspace.sqlite3")
        op = body.get("op")
        fields = set(body)
        if op == "list" and fields - {"term"} == {"op", "day", "tab"}:
            return _view(_Reader(path), body["tab"], _day(body["day"]),
                         _text(body.get("term", ""), 100, optional=True))
        if body.get("confirmed") is not True:
            raise ValueError(INVALID)
        if op == "log" and fields == {"op", "note", "confirmed"}:
            note = _text(body["note"], 4000)
            store = Records(path.parent)
            store.log(note)
            return _view(store, "journal", None)
        if op == "count" and fields == {"op", "name", "unit", "amount", "minimum", "confirmed"}:
            name, unit = _text(body["name"], 100), _text(body["unit"], 30)
            amount, minimum = body["amount"], body["minimum"]
            if not all(type(n) in (int, float) and 0 <= n <= 10**12 for n in (amount, minimum)):
                raise ValueError(INVALID)
            store = Records(path.parent)
            store.count(name, unit, amount, minimum)
            return _view(store, "stock", None)
        if op == "mark" and fields == {"op", "day", "index", "done", "confirmed"}:
            day, index, done = _day(body["day"]), body["index"], body["done"]
            if type(index) is not int or not 0 <= index < len(TASKS) or type(done) is not bool:
                raise ValueError(INVALID)
            store = Records(path.parent)
            store.mark(day, index, done)
            return _view(store, "tasks", day)
        raise ValueError(INVALID)
    except (sqlite3.Error, OSError, RuntimeError, UnicodeError):
        raise ValueError("记录不可用，请检查本机工作区、权限和数据完整性。") from None
