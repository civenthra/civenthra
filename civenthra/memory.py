"""Confirmed private relationships. Labels and excerpts are user-supplied evidence."""
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from uuid import uuid4


TYPES = ("人物", "时间", "事件", "书籍", "课程", "物资", "概念")
LIMITS = {"left": 160, "right": 160, "relation": 80, "label": 512, "quote": 4096}
FIELDS = set(LIMITS) | {"leftType", "rightType"}
MAX_LINKS = 500
INVALID = "请核对记忆字段和操作确认。"
CHANGED = "记忆已被修改或删除，请刷新后重试。"
UNAVAILABLE = "记忆库不可用，请检查本机目录、权限和数据完整性。"


def _fields(item):
    if not isinstance(item, dict) or set(item) != FIELDS:
        raise ValueError(INVALID)
    result = {}
    for key in ("leftType", "rightType"):
        if item[key] not in TYPES:
            raise ValueError(INVALID)
        result[key] = item[key]
    for key, limit in LIMITS.items():
        value = item[key]
        if not isinstance(value, str) or not value.strip() or len(value) > limit or "\x00" in value:
            raise ValueError(INVALID)
        result[key] = value.strip()
    return result


def _identity(item):
    key, version = item["id"], item["version"]
    if (not isinstance(key, str) or not re.fullmatch("[0-9a-f]{32}", key)
            or type(version) is not int or not 1 <= version < 2**63 - 1):
        raise ValueError(INVALID)
    return key, version


def _snapshot(db):
    # The graph is a projection of current rows. No separate cache to invalidate.
    items, nodes = [], set()
    for key, version, payload in db.execute(
            "SELECT id,version,payload FROM links ORDER BY rowid DESC LIMIT ?", (MAX_LINKS + 1,)):
        if len(items) == MAX_LINKS:
            raise ValueError(UNAVAILABLE)
        item = _fields(json.loads(payload))
        item.update(id=key, version=version)
        _identity(item)
        items.append(item)
        nodes.update((item[side + "Type"], item[side]) for side in ("left", "right"))
    return dict(items=items, nodes=len(nodes), links=len(items))


def private_database(workspace, name="knowledge.sqlite3", *, desktop=False):
    if name not in ("knowledge.sqlite3", "classroom.sqlite3", "workspace.sqlite3"):
        raise ValueError(UNAVAILABLE)
    root = workspace.absolute()
    path = (root if desktop else root / ".private") / name
    for entry in (root, path.parent, path, *(Path(str(path) + s) for s in ("-journal", "-wal", "-shm"))):
        if entry.is_symlink() or entry.resolve() != entry:
            raise ValueError(UNAVAILABLE)
        if entry not in (root, path.parent) and entry.exists():
            if not entry.is_file() or entry.stat().st_nlink != 1:
                raise ValueError(UNAVAILABLE)
    return path


class Store:
    def __init__(self, workspace: Path):
        self.workspace = workspace

    def request(self, body):
        try:
            return self._request(body)
        except (sqlite3.Error, OSError, RuntimeError, UnicodeError, json.JSONDecodeError):
            raise ValueError(UNAVAILABLE) from None

    def _request(self, body):
        if not isinstance(body, dict):
            raise ValueError(INVALID)
        op = body.get("op")
        if set(body) == {"op"} and op in ("list", "export", "rebuild"):
            path = private_database(self.workspace)
            if not path.exists():
                return dict(items=[], nodes=0, links=0)
            with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
                return _snapshot(db)
        if body.get("confirmed") is not True:
            raise ValueError(INVALID)
        identity = None
        if op == "save" and set(body) == {"op", "confirmed", "item"} and isinstance(body["item"], dict):
            item = body["item"].copy()
            if {"id", "version"} <= item.keys():
                identity = _identity(item)
                del item["id"], item["version"]
            payload = json.dumps(_fields(item), ensure_ascii=False)
            payload.encode("utf-8")
        elif op == "delete" and set(body) == {"op", "confirmed", "id", "version"}:
            identity = _identity(body)
        else:
            raise ValueError(INVALID)
        path = private_database(self.workspace)
        if identity and not path.exists():
            raise ValueError(CHANGED)
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("PRAGMA secure_delete=ON")
            db.execute("BEGIN IMMEDIATE")
            db.execute("""CREATE TABLE IF NOT EXISTS links(
                id TEXT PRIMARY KEY, version INTEGER NOT NULL, payload TEXT NOT NULL)""")
            if not identity:
                if db.execute("SELECT count(*) FROM links").fetchone()[0] >= MAX_LINKS:
                    raise ValueError(f"已达到 {MAX_LINKS} 条关系上限，请先整理记忆。")
                db.execute("INSERT INTO links VALUES(?,1,?)", (uuid4().hex, payload))
            elif op == "delete":
                if not db.execute("DELETE FROM links WHERE id=? AND version=?", identity).rowcount:
                    raise ValueError(CHANGED)
            else:
                if not db.execute("""UPDATE links SET payload=?, version=version+1
                                     WHERE id=? AND version=?""", (payload, *identity)).rowcount:
                    raise ValueError(CHANGED)
            return _snapshot(db)
