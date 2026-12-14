"""Finite local study commands. Only server-held plans reach execute()."""
from __future__ import annotations

import filecmp
import hashlib
import json
import os
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from . import conversation, library, safety
from .collect import CollectionError


class StudyError(ValueError):
    """Safe to display without exposing paths or raw provider errors."""


def _catalog(workspace, mode):
    path = workspace / "catalog.sqlite3"
    if path.resolve().parent != workspace.resolve() or not path.is_file():
        raise StudyError("未找到本机书库，请先入库并建立索引。")
    db = sqlite3.connect(path.as_uri() + "?mode=" + mode, uri=True)
    db.row_factory = sqlite3.Row
    return db


def _scope(db, args, command):
    row = library.book(db, args)
    title = json.loads(row["record"])["title"][:100]
    count = db.execute("SELECT chapters FROM books_indexed WHERE item=?", (args.item,)).fetchone()[0]
    digest = hashlib.sha256(row["sha256"].encode())
    translating = command == "翻译"
    found = 0
    for section in db.execute("""SELECT seq,heading,body FROM chapter_text
            WHERE item=? AND target=? AND model=? ORDER BY seq""",
            (args.item, "" if translating else args.target, "" if translating else args.model)):
        digest.update(json.dumps(tuple(section), ensure_ascii=False).encode())
        found += 1
    if not count or found != count:
        raise StudyError("章节不完整，请先完成索引或续译。")
    fingerprint = digest.hexdigest()
    if translating:
        action = "translate"
        detail = ("仅将未译章节发到本机 127.0.0.1:8080 的 local 模型，简体中文草稿存入 "
                  "catalog.sqlite3。确认表示你拥有翻译许可并信任此服务。")
    else:
        action = "export"
        args.output = args.workspace / "exports" / f"{args.item}-{args.target or 'original'}-{fingerprint[:16]}.jsonl"
        if args.output.parent.resolve() != args.output.parent:
            raise StudyError("导出文件夹不能是链接。")
        detail = f"写入书库下的 exports/{args.output.name}，仅供本机使用。"
    return dict(action=action, title=f"{command} #{args.item}", command=command, item=args.item,
                fingerprint=fingerprint, summary=f"《{title}》共 {count} 节。{detail}无云端费用。")


def _args(workspace, item, command):
    original = command == "导出原文"
    return SimpleNamespace(workspace=workspace.resolve(), item=item, port=8080,
                           target="" if original else "zh-CN", model="" if original else "local")


def plan(question: str, workspace: Path) -> dict | None:
    text = question.strip()
    english = re.fullmatch(r"search library +(.{1,200})", text, re.IGNORECASE)
    if english:
        return dict(action="search", title="Search library", query=english[1], locale="en",
                    summary=f"Find up to three local excerpts for “{english[1]}”. Read only, no cost.")
    search = re.fullmatch(r"(?:搜索|检索)(?:书库)?[\s：:]+(.{1,200})", text)
    if search:
        return dict(action="search", title="搜索书库", query=search[1],
                    summary=f"检索「{search[1]}」，最多返回 3 条本机原文摘录。只读，无费用。")
    match = re.fullmatch(r"(翻译|导出原文|导出译文)\s*#?([1-9][0-9]{0,17})", text)
    if not match:
        return None
    args = _args(workspace, int(match[2]), match[1])
    try:
        with closing(_catalog(args.workspace, "ro")) as db:
            db.execute("BEGIN")
            return _scope(db, args, match[1])
    except (sqlite3.Error, CollectionError) as exc:
        raise StudyError("请确认书号、入库许可、文件完整性及索引状态。") from exc


def _export(db, args):
    output = args.output
    output.parent.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as folder:
        args.output = Path(folder) / "book.jsonl"
        result = library.export(db, args)
        try:
            # Publish complete files only, never overwrite an existing destination.
            os.link(args.output, output)
        except FileExistsError:
            if output.is_symlink() or not output.is_file():
                raise StudyError("导出目标异常，请检查导出目录。") from None
            if not filecmp.cmp(args.output, output, shallow=False):
                raise StudyError("同名文件内容不同，已保留原文件。") from None
    return dict(summary=f"已导出 {result['exported']} 节至 exports/{output.name}。")


def execute(plan: dict, workspace: Path) -> dict:
    try:
        if plan["action"] == "search":
            _catalog(workspace.resolve(), "ro").close()
            rows = conversation.retrieve(workspace, plan["query"], 0)
            snippets = [f"{label}\n{quote}" for label, quote in rows
                        if safety.assess(label + "\n" + quote, [])["allowed"]]
            empty = "No matching passages." if plan.get("locale") == "en" else "没有匹配的可用原文。"
            return dict(summary="\n\n".join(snippets) or empty)
        args = _args(workspace, plan["item"], plan["command"])
        lock_path = args.workspace / "writer.sqlite3"
        if lock_path.resolve() != lock_path:
            raise StudyError("请检查书库写入锁。")
        with closing(sqlite3.connect(lock_path, timeout=0)) as lock:
            lock.execute("BEGIN IMMEDIATE")
            with closing(_catalog(args.workspace, "rw" if plan["action"] == "translate" else "ro")) as db:
                if _scope(db, args, plan["command"]) != plan:
                    raise StudyError("书库内容已变化，请重新预览。")
                if plan["action"] == "export":
                    return _export(db, args)
                result = library.translate_book(db, args)
                return dict(summary=f"新增 {result['translated']} 节简体中文机器译稿。可用「导出译文 #{args.item}」保存。")
    except (sqlite3.Error, OSError, CollectionError) as exc:
        raise StudyError("操作未完成，请检查入库许可、索引、文件和本机服务。重新预览可从已译章节后继续。") from exc
