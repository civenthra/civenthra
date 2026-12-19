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


EN_COMMANDS = {"translate": "翻译", "export original": "导出原文", "export translation": "导出译文"}


def _catalog(workspace, mode, english=False):
    path = workspace / "catalog.sqlite3"
    if path.resolve().parent != workspace.resolve() or not path.is_file():
        raise StudyError("Local library not found. Admit and index books first."
                         if english else "未找到本机书库，请先入库并建立索引。")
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
        raise StudyError("Incomplete chapters. Finish indexing or translating first."
                         if args.english else "章节不完整，请先完成索引或续译。")
    fingerprint = digest.hexdigest()
    if translating:
        action = "translate"
        detail = ("仅将未译章节发到本机 127.0.0.1:8080 的 local 模型，简体中文草稿存入 "
                  "catalog.sqlite3。确认表示你拥有翻译许可并信任此服务。")
    else:
        action = "export"
        args.output = args.workspace / "exports" / f"{args.item}-{args.target or 'original'}-{fingerprint[:16]}.jsonl"
        if args.output.parent.resolve() != args.output.parent:
            raise StudyError("The export folder cannot be a link." if args.english else "导出文件夹不能是链接。")
        detail = f"写入书库下的 exports/{args.output.name}，仅供本机使用。"
    if args.english:
        name = next(key for key, value in EN_COMMANDS.items() if value == command)
        if translating:
            detail = ("Only untranslated chapters go to the local model at 127.0.0.1:8080. "
                      "Simplified Chinese drafts are saved in catalog.sqlite3. "
                      "Confirm only if you have translation rights and trust this service.")
        else:
            content = "Simplified Chinese drafts" if args.target else "original text"
            detail = f"Save {content} to exports/{args.output.name} in your library for local use only."
        return dict(action=action, title=f"{name.capitalize()} #{args.item}", command=command,
                    item=args.item, locale="en", fingerprint=fingerprint,
                    summary=f"“{title}” ({count} chapters). {detail} No cloud charges.")
    return dict(action=action, title=f"{command} #{args.item}", command=command, item=args.item,
                fingerprint=fingerprint, summary=f"《{title}》共 {count} 节。{detail}无云端费用。")


def _args(workspace, item, command, english=False):
    original = command == "导出原文"
    return SimpleNamespace(workspace=workspace.resolve(), item=item, port=8080, english=english,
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
    en = re.fullmatch(r"(translate|export original|export translation) +#?([1-9][0-9]{0,17})",
                      text, re.IGNORECASE | re.ASCII)
    if en:
        command, item = EN_COMMANDS[en[1].lower()], en[2]
    elif match:
        command, item = match[1], match[2]
    else:
        return None
    args = _args(workspace, int(item), command, bool(en))
    try:
        with closing(_catalog(args.workspace, "ro", args.english)) as db:
            db.execute("BEGIN")
            return _scope(db, args, command)
    except (sqlite3.Error, CollectionError) as exc:
        if en:
            raise StudyError("Check the book ID, admission, file integrity and index.") from exc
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
                raise StudyError("Invalid export destination."
                                 if args.english else "导出目标异常，请检查导出目录。") from None
            if not filecmp.cmp(args.output, output, shallow=False):
                raise StudyError("A different file exists. It was preserved."
                                 if args.english else "同名文件内容不同，已保留原文件。") from None
    if args.english:
        return dict(summary=f"Exported {result['exported']} chapters to exports/{output.name}.")
    return dict(summary=f"已导出 {result['exported']} 节至 exports/{output.name}。")


def execute(plan: dict, workspace: Path) -> dict:
    english = plan.get("locale") == "en"
    try:
        if plan["action"] == "search":
            _catalog(workspace.resolve(), "ro", english).close()
            rows = conversation.retrieve(workspace, plan["query"], 0)
            snippets = [f"{label}\n{quote}" for label, quote in rows
                        if safety.assess(label + "\n" + quote, [])["allowed"]]
            empty = "No matching passages." if english else "没有匹配的可用原文。"
            return dict(summary="\n\n".join(snippets) or empty)
        args = _args(workspace, plan["item"], plan["command"], english)
        lock_path = args.workspace / "writer.sqlite3"
        if lock_path.resolve() != lock_path:
            raise StudyError("Check the library write lock." if english else "请检查书库写入锁。")
        with closing(sqlite3.connect(lock_path, timeout=0)) as lock:
            lock.execute("BEGIN IMMEDIATE")
            mode = "rw" if plan["action"] == "translate" else "ro"
            with closing(_catalog(args.workspace, mode, english)) as db:
                if _scope(db, args, plan["command"]) != plan:
                    raise StudyError("Library changed. Preview again." if english else "书库内容已变化，请重新预览。")
                if plan["action"] == "export":
                    return _export(db, args)
                result = library.translate_book(db, args)
                if english:
                    return dict(summary=f"New Simplified Chinese draft chapters: {result['translated']}. "
                                        f"Save with “Export translation #{args.item}”.")
                return dict(summary=f"新增 {result['translated']} 节简体中文机器译稿。可用「导出译文 #{args.item}」保存。")
    except (sqlite3.Error, OSError, CollectionError) as exc:
        if english:
            raise StudyError("Check library permissions, index, files and local service. "
                             "Preview again to resume translation.") from exc
        raise StudyError("操作未完成，请检查入库许可、索引、文件和本机服务。重新预览可从已译章节后继续。") from exc
