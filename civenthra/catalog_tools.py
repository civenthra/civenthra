"""Fixed, explicitly confirmed online operations for the local Web workbench."""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit

from . import bulk, transfer
from .collect import CollectionError, DEFAULT_MAX_BYTES

_DOWNLOADS = {"下载已复核书目": "download", "重试已复核下载": "retry"}
_CHANGED = "复核队列已变化，请重新预览。"


def _root(workspace):
    root = workspace.resolve()
    for name in ("", "catalog.sqlite3", "catalog.sqlite3-shm", "catalog.sqlite3-wal",
                 "catalog.sqlite3-journal", "quarantine"):
        path = root / name
        if path.is_symlink() or path.resolve() != path:
            raise ValueError("目录中含有链接，请检查工作区。")
    return root


def _queue(db, action, limit):
    hashes, hosts = [], set()
    for row in bulk.rows(db, "failed" if action == "retry" else "approved", limit):
        record, review = json.loads(row["record"]), json.loads(row["review"])
        transfer.validate(record, review)
        hosts.add(urlsplit(record["download_url"]).hostname)
        hashes.append(hashlib.sha256(bulk.encode(list(row)).encode()).hexdigest())
    return hashes, sorted(hosts)


def plan(question: str, workspace: Path) -> dict | None:
    question = question.strip()
    if question.startswith("采集目录"):
        match = re.fullmatch(r"采集目录 +([\w ]{1,60})", question)
        if not match:
            raise ValueError("请输入简短的公开主题，例如「采集目录 光学」。")
        query = match[1]
        _root(workspace)
        return dict(action="harvest", title="采集公开目录", query=query,
                    summary=f"联网向 OpenAlex 发送「{query}」，最多 10 条元数据写入工作区 catalog.sqlite3。"
                            "不下载原文。如已配置 API 密钥将使用它，可能消耗账户额度和流量。")
    action = _DOWNLOADS.get(question)
    if not action:
        return None
    path = _root(workspace) / "catalog.sqlite3"
    if not path.is_file():
        raise ValueError("未找到工作区 catalog.sqlite3，请先采集并人工复核。")
    # Immutable SQLite reads never create a WAL or shared-memory file on preview.
    try:
        with closing(sqlite3.connect(path.as_uri() + "?immutable=1", uri=True)) as db:
            db.row_factory = sqlite3.Row
            hashes, hosts = _queue(db, action, 10)
    except (sqlite3.Error, CollectionError, ValueError, KeyError, TypeError, AttributeError):
        raise ValueError("无法验证目录或复核信息，请关闭其他采集任务并检查授权。") from None
    if not hashes:
        raise ValueError("没有符合条件的条目，请在工作区中检查人工复核或下载状态。")
    return dict(action=action, title=question, hashes=hashes,
                summary=f"联网访问 {'、'.join(hosts)}，下载 {len(hashes)} 条已复核原文至 "
                        "工作区 quarantine/，每条最多 64 MiB。可能产生流量费用，入库仍需人工确认。")


def _run(task, workspace):
    root = _root(workspace)
    action = task["action"]
    if action == "harvest":
        query = task["query"]
        if plan("采集目录 " + query, workspace) != task:
            raise ValueError(_CHANGED)
        with closing(bulk.connect(root)) as db:
            result = bulk.harvest(db, SimpleNamespace(stem=False, query=[query], source="openalex",
                                  page_size=10, pages_per_query=1, max_pages=1))
            if result["failed_this_run"]:
                raise CollectionError("metadata unavailable")
            count = db.execute("""SELECT count(*) FROM hits h JOIN jobs j ON j.id=h.job
                                  WHERE j.source='openalex' AND j.query=? AND j.label=?
                                  AND j.size=10 AND j.profile='all'""", (query, query)).fetchone()[0]
            status = "已采集" if result["pages_committed"] else "已有"
            return {"summary": f"工作区 catalog.sqlite3 中{status} {count} 条相关元数据。请先人工复核，再下载。"}
    if action not in _DOWNLOADS.values() or not 1 <= len(task["hashes"]) <= 10:
        raise ValueError(_CHANGED)
    options = SimpleNamespace(command="fetch", retry=action == "retry", limit=1,
                              fallback=False, workspace=root, max_bytes=DEFAULT_MAX_BYTES, reserve_mib=256)
    done = failed = 0
    with closing(bulk.connect(root)) as db:
        for index, expected in enumerate(task["hashes"]):
            # Lock only this transfer. The existing bulk pipeline commits each receipt.
            db.execute("BEGIN IMMEDIATE")
            snapshot = task["hashes"] if index == 0 else [expected]
            if _queue(db, action, len(snapshot))[0] != snapshot:
                raise ValueError(_CHANGED)
            result = bulk.process(db, options)
            done += result["succeeded"]
            failed += result["failed_this_run"]
    hint = "可发送「重试已复核下载」。" if failed else "入库前请人工复核。"
    return {"summary": f"隔离区下载成功 {done} 条，失败 {failed} 条。{hint}"}


def execute(plan: dict, workspace: Path) -> dict:
    # Only the dedicated worker goes online. The serving process keeps its network guard.
    try:
        result = subprocess.run(
            [sys.executable, "-E", "-s", "-B", "-X", "utf8", "-m", "civenthra.catalog_tools"],
            cwd=Path(__file__).resolve().parents[1], input=bulk.encode([plan, str(workspace.resolve())]),
            capture_output=True, encoding="utf-8", timeout=600, check=True,
        )
        return json.loads(result.stdout)
    except (subprocess.SubprocessError, OSError, ValueError):
        raise ValueError("目录任务未完成。请检查网络、额度和复核状态，重新预览后可接续已保存的进度。") from None


if __name__ == "__main__":
    task, directory = json.load(sys.stdin)
    print(bulk.encode(_run(task, Path(directory))))
