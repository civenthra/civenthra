"""Plaintext, local-only snapshots of confirmed knowledge and classroom state."""
import json
import shutil
import sqlite3
import tempfile
import time
from contextlib import closing, contextmanager
from pathlib import Path

from . import memory, progress
from .authorizations import file_sha256

TABLES = {
    "knowledge.sqlite3": ("links", ["id", "version", "payload"]),
    "classroom.sqlite3": ("lessons", ["course", "version", "edits", "completed"]),
}
LIFE = "workspace.sqlite3"
LIFE_TABLES = {
    "journal": ["id", "stamp", "note", "video"],
    "stock": ["id", "stamp", "name", "unit", "amount", "minimum"],
    "tasks": ["day", "task"],
}
MANIFEST = "manifest.json"
INVALID = "备份无效，请检查清单、文件完整性和数据库结构。"


def _directory(path):
    path = Path(path).absolute()
    if path.is_symlink() or path.resolve() != path:
        raise ValueError("目录不能包含链接。")
    return path


@contextmanager
def _stage(dest, sources):
    dest = _directory(dest)
    if dest.exists():
        raise ValueError("请选择尚不存在的新目录。")
    dest.parent.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(dest.parent).free < sum(p.stat().st_size for p in sources):
        raise ValueError("磁盘空间不足。")
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        folder = Path(temp) / "staged"
        folder.mkdir(mode=0o700)
        yield folder
        if dest.exists() or dest.is_symlink():
            raise ValueError("目标目录已存在。")
        folder.rename(dest)


def _check(path, digest):
    if path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1 or file_sha256(path) != digest:
        raise ValueError(INVALID)
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        expected = LIFE_TABLES if path.name == LIFE else dict([TABLES[path.name]])
        objects = db.execute("SELECT type,name FROM sqlite_master WHERE name NOT GLOB 'sqlite_*'").fetchall()
        if set(objects) != {("table", name) for name in expected}:
            raise ValueError(INVALID)
        for table, fields in expected.items():
            columns = [c[0] for c in db.execute("SELECT name FROM pragma_table_xinfo(?)", (table,))]
            if columns != fields:
                raise ValueError(INVALID)
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError(INVALID)
        if path.name == "knowledge.sqlite3":
            memory._snapshot(db)
        elif path.name == "classroom.sqlite3":
            for key, version in db.execute("SELECT course, version FROM lessons"):
                if not isinstance(key, str) or not isinstance(version, int) or version < 1:
                    raise ValueError(INVALID)
                progress.read(db, key, 3)


def verify(dest: Path) -> dict:
    """Check a trusted snapshot. A checksum cannot authenticate its author."""
    try:
        root = _directory(dest)
        path = root / MANIFEST
        if (path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1
                or path.stat().st_size > 1024):
            raise ValueError(INVALID)
        record = json.loads(path.read_text("utf8"))
        files = record["files"]
        if (set(record) != {"schema", "files"} or type(record["schema"]) is not int or record["schema"] != 1
                or not isinstance(files, dict) or not files or not files.keys() <= (TABLES.keys() | {LIFE})
                or {p.name for p in root.iterdir()} != set(files) | {MANIFEST}):
            raise ValueError(INVALID)
        for name, digest in files.items():
            _check(root / name, digest)
        return record
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, RuntimeError) as exc:
        raise ValueError(INVALID) from exc


def _copy_database(source, target):
    started = time.monotonic()

    def check_lock(status, remaining, total):
        if status in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED) and time.monotonic() - started > 5:
            raise ValueError("数据库忙，请关闭工作台后重试。")

    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as db:
        with closing(sqlite3.connect(target)) as copy:
            db.backup(copy, pages=256, progress=check_lock)
            copy.execute("PRAGMA journal_mode=DELETE")


def backup(workspace: Path, dest: Path, *, include_life=False, desktop=None) -> dict:
    """Stop writers first. SQLite provides a consistent snapshot per database."""
    try:
        sources = [memory.private_database(workspace, name) for name in TABLES]
        if desktop is not None:
            if include_life or memory.private_database(workspace, LIFE).exists():
                raise ValueError("不能合并两份生活记录，请分开备份。")
            legacy = memory.private_database(desktop, LIFE, desktop=True)
            if not legacy.is_file():
                raise ValueError("未找到旧版生活数据库。")
            sources.append(legacy)
        elif include_life:
            current = memory.private_database(workspace, LIFE)
            if not current.is_file():
                raise ValueError("未找到生活数据库。")
            sources.append(current)
        sources = [p for p in sources if p.exists()]
        if not sources:
            raise ValueError("未找到知识图谱或课堂进度数据库。")
        with _stage(dest, sources) as folder:
            files = {}
            for source in sources:
                target = folder / source.name
                _copy_database(source, target)
                files[source.name] = file_sha256(target)
            record = dict(schema=1, files=files)
            (folder / MANIFEST).write_text(json.dumps(record, sort_keys=True), encoding="utf8")
            return verify(folder)
    except (OSError, sqlite3.Error) as exc:
        raise ValueError("备份失败，请检查数据库、磁盘空间和目录权限。") from exc


def restore(dest: Path, new_workspace: Path) -> dict:
    """Verify before copying and again before making the new workspace visible."""
    record = verify(dest)
    root = _directory(dest)
    if _directory(new_workspace).is_relative_to(root):
        raise ValueError("恢复目录不能位于备份内。")
    try:
        with _stage(new_workspace, [root / name for name in record["files"]]) as folder:
            private = folder / ".private"
            private.mkdir(mode=0o700)
            for name, digest in record["files"].items():
                target = private / name
                shutil.copyfile(root / name, target)
                _check(target, digest)
            return record
    except (OSError, sqlite3.Error) as exc:
        raise ValueError("恢复失败，请检查磁盘空间和目录权限。") from exc
