"""Resumable collection into a private SQLite workspace, separate from retrieval."""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sqlite3
import sys
import time
import unicodedata
from contextlib import ExitStack, closing
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from . import discovery, quality, transfer
from .review import write_review
from .collect import CollectionError, DEFAULT_MAX_BYTES
from .sources import RIGHTS_BASES

SEEDS = Path(__file__).with_name("stem_seeds.json")
SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
 id INTEGER PRIMARY KEY, source TEXT, profile TEXT, label TEXT, query TEXT,
 size INTEGER, pages INTEGER DEFAULT 0, cursor TEXT DEFAULT '',
 UNIQUE(source,profile,label,query,size)
);
CREATE TABLE IF NOT EXISTS job_errors (job INTEGER PRIMARY KEY, error TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS attempts (item INTEGER PRIMARY KEY, turn INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS turns ON attempts(turn);
CREATE TABLE IF NOT EXISTS items (
 id INTEGER PRIMARY KEY, source TEXT, uid TEXT, record TEXT NOT NULL,
 edition TEXT NOT NULL, state TEXT NOT NULL, review TEXT, error TEXT,
 sha256 TEXT, path TEXT, UNIQUE(source,uid)
);
CREATE TABLE IF NOT EXISTS locations (
 item INTEGER, url TEXT, details TEXT NOT NULL, PRIMARY KEY(item,url)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS switches (
 item INTEGER, previous_record TEXT, previous_review TEXT, previous_error TEXT,
 changed TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS hits (
 job INTEGER, item INTEGER, PRIMARY KEY(job,item)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS topics ON hits(item,job);
CREATE INDEX IF NOT EXISTS queue ON items(state,id);
CREATE INDEX IF NOT EXISTS editions ON items(edition);
CREATE INDEX IF NOT EXISTS hashes ON items(sha256);
"""


def connect(root):
    root.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(root / "catalog.sqlite3", timeout=5)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.executescript(SCHEMA)
    return db


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def edition_key(record):
    doi = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:\s*)", "", record["doi"].strip().lower())
    if re.fullmatch(r"10\.\d{4,9}/\S+", doi):
        return "doi:" + doi
    parts = [re.sub(r"\W+", "", unicodedata.normalize("NFKC", record[k]).casefold())
             for k in ("title", "author", "year")]
    if all(parts):
        return "edition:" + encode(parts)
    return record["source"] + ":" + record["uid"]


def save_page(db, job, records, cursor):
    # One commit includes both records and position. Interrupted pages replay safely.
    with db:
        for raw in records:
            record = dict(raw, source=job["source"])
            options = record.pop("alternatives", [])
            if record["download_url"]:
                state = "ready"
            else:
                state = "pending" if job["source"] == "ia" else "no_pdf"
            item = db.execute("""
                INSERT INTO items(source,uid,record,edition,state) VALUES(?,?,?,?,?)
                ON CONFLICT(source,uid) DO UPDATE SET record=excluded.record,
                    state='ready',edition=excluded.edition
                WHERE items.state='no_pdf' AND excluded.state='ready' RETURNING id
            """, (job["source"], record["uid"], encode(record), edition_key(record), state)).fetchone()
            if item is None:
                item = db.execute("SELECT id FROM items WHERE source=? AND uid=?",
                                  (job["source"], record["uid"])).fetchone()
            if record["source"] == "openalex" and record["download_url"]:
                options.insert(0, {k: record[k] for k in ("download_url", "landing_url", "license")})
                for option in options:
                    db.execute("INSERT OR IGNORE INTO locations VALUES(?,?,?)",
                               (item[0], option["download_url"], encode(option)))
            db.execute("INSERT OR IGNORE INTO hits VALUES(?,?)", (job["id"], item[0]))
        db.execute("DELETE FROM job_errors WHERE job=?", (job["id"],))
        db.execute("UPDATE jobs SET pages=pages+1,cursor=? WHERE id=?",
                   (cursor, job["id"]))


_delays = {}


def request(func, *args, **kwargs):
    # Separate congestion signals by service without raising the request rate.
    if func is discovery.page:
        host = args[0]
    elif func is discovery.resolve_ia:
        host = "ia"
    else:
        host = urlsplit(args[0]["download_url"]).hostname
    for attempt in range(3):
        try:
            result = func(*args, **kwargs)
            _delays[host] = max(2, _delays.get(host, 2) - 1)
            return result
        except discovery.TransientError as exc:
            _delays[host] = min(30, 2 * _delays.get(host, 2))
            delay = max(4 * 2**attempt, getattr(exc, "retry_after", 0) or 0)
            if attempt == 2 or delay > 120:
                raise
            time.sleep(delay)
        finally:
            time.sleep(_delays.get(host, 2))


def harvest(db, args):
    seeds = json.loads(SEEDS.read_text(encoding="utf-8"))["seeds"] if args.stem else [
        (query, query) for query in args.query]
    profile = args.profile if args.source == "ia" else "all"
    jobs = []
    with db:
        for label, query in seeds:
            key = (args.source, profile, label, query, args.page_size)
            db.execute("INSERT OR IGNORE INTO jobs(source,profile,label,query,size) VALUES(?,?,?,?,?)", key)
            jobs.append(db.execute("""SELECT id FROM jobs WHERE source=? AND profile=?
                                  AND label=? AND query=? AND size=?""", key).fetchone()[0])
    count = failures = 0
    # Prefer untouched topics over previously failing ones even with a one-page budget.
    blocked = {r[0] for r in db.execute("SELECT job FROM job_errors")}
    for job_id in sorted(jobs, key=blocked.__contains__):
        while count + failures < args.max_pages:
            job = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
            if job["cursor"] is None or job["pages"] >= args.pages_per_query:
                break
            try:
                records, cursor = request(discovery.page, args.source, job["query"],
                                          job["cursor"], args.page_size, profile)
                if cursor is not None and cursor == job["cursor"]:
                    raise CollectionError("non-advancing cursor")
            except CollectionError as exc:
                reason = f"{args.source} job {job_id} page {job['pages']+1}: {exc}"
                if isinstance(exc, discovery.TransientError) or str(exc).startswith(("metadata HTTP 401", "metadata HTTP 403")):
                    raise CollectionError(reason) from exc
                with db:
                    db.execute("INSERT OR REPLACE INTO job_errors VALUES(?,?)", (job_id, str(exc)[:300]))
                print(reason, file=sys.stderr)
                failures += 1
                break
            save_page(db, job, records, cursor)
            count += 1
            if count % 25 == 0:
                print(f"pages committed this run: {count}", file=sys.stderr, flush=True)
        if count + failures >= args.max_pages:
            break
    return {"pages_committed": count, "failed_this_run": failures}


def rows(db, state, limit):
    if state in ("unresolved", "failed"):
        # Snapshot identifiers before modifying attempts, never retry a row twice in one pass.
        queue = db.execute("""SELECT i.id FROM items i LEFT JOIN attempts a ON i.id=a.item
                              WHERE state=? ORDER BY coalesce(a.turn,0), i.id LIMIT ?""",
                           (state, limit)).fetchall()
        for (item,) in queue:
            yield db.execute("SELECT * FROM items WHERE id=?", (item,)).fetchone()
        return
    last = 0
    while limit:
        batch = db.execute("SELECT * FROM items WHERE state=? AND id>? ORDER BY id LIMIT ?",
                           (state, last, min(250, limit))).fetchall()
        if not batch:
            return
        for row in batch:
            yield row
            last = row["id"]
            limit -= 1


def alternate_records(db, row):
    record = json.loads(row["record"])
    for (details,) in db.execute("SELECT details FROM locations WHERE item=? AND url<>? ORDER BY url",
                                 (row["id"], record["download_url"])):
        yield dict(record, **json.loads(details))
    for (data,) in db.execute("""SELECT record FROM items WHERE edition=? AND id<>?
                                AND state IN ('ready','approved','failed') ORDER BY id LIMIT 20""",
                              (row["edition"], row["id"])):
        yield json.loads(data)


def switch_location(db, args):
    with db:
        row = db.execute("SELECT * FROM items WHERE source='openalex' AND uid=?", (args.uid,)).fetchone()
        if row is None or row["state"] not in ("ready", "failed"):
            raise CollectionError("choose a ready or failed OpenAlex record")
        selected = db.execute("SELECT details FROM locations WHERE item=? AND url=?",
                              (row["id"], args.url)).fetchone()
        previous = json.loads(row["record"])
        if not selected or args.url == previous["download_url"]:
            raise CollectionError("choose a different discovered location for the same work")
        old = {k: previous[k] for k in ("download_url", "landing_url", "license")}
        db.execute("INSERT OR IGNORE INTO locations VALUES(?,?,?)",
                   (row["id"], old["download_url"], encode(old)))
        db.execute("INSERT INTO switches(item,previous_record,previous_review,previous_error) VALUES(?,?,?,?)",
                   (row["id"], row["record"], row["review"], row["error"]))
        previous.update(json.loads(selected[0]))
        db.execute("UPDATE items SET state='ready',record=?,review=NULL,error=NULL WHERE id=?",
                   (encode(previous), row["id"]))
    return {"needs_review": args.uid}


def delivery_queue(db, state, limit, fallback):
    if not fallback:
        yield from rows(db, state, limit)
        return
    # On failure prefer the next individually approved record with the exact DOI.
    # Recheck state because a prefetched row may already have been processed.
    for candidate in rows(db, state, 2**31 - 1):
        row = db.execute("SELECT * FROM items WHERE id=? AND state=?",
                         (candidate["id"], state)).fetchone()
        while row is not None and limit:
            key = row["edition"]
            if key.startswith("doi:") and db.execute(
                    "SELECT 1 FROM items WHERE edition=? AND state IN ('downloaded','admitted')",
                    (key,)).fetchone():
                break
            yield row
            limit -= 1
            if not key.startswith("doi:") or not db.execute(
                    "SELECT 1 FROM items WHERE id=? AND state='failed'", (row["id"],)).fetchone():
                break
            row = db.execute("SELECT * FROM items WHERE edition=? AND state='approved' ORDER BY id LIMIT 1",
                             (key,)).fetchone()
        if not limit:
            break


def process(db, args):
    resolving = args.command == "resolve"
    initial = "pending" if resolving else "approved"
    failed_state = "unresolved" if resolving else "failed"
    succeeded = failed = 0
    state = failed_state if args.retry else initial
    total = min(args.limit, db.execute("SELECT count(*) FROM items WHERE state=?", (state,)).fetchone()[0])
    started = time.monotonic()
    for row in delivery_queue(db, state, args.limit, not resolving and args.fallback):
        record = json.loads(row["record"])
        try:
            if resolving:
                record.update(request(discovery.resolve_ia, record["uid"]))
                with db:
                    db.execute("UPDATE items SET state='ready',record=?,error=NULL WHERE id=?",
                               (encode(record), row["id"]))
            else:
                if shutil.disk_usage(args.workspace).free < args.max_bytes + args.reserve_mib * 1024**2:
                    raise OSError("insufficient free space for the file cap and reserve; queue preserved")
                receipt = request(transfer.fetch, record, json.loads(row["review"]),
                                  args.workspace / "quarantine",
                                  max_bytes=args.max_bytes)
                with db:
                    db.execute("UPDATE items SET state='downloaded',sha256=?,path=?,error=NULL WHERE id=?",
                               (receipt["sha256"], receipt["path"], row["id"]))
            succeeded += 1
        except CollectionError as exc:
            # A publisher outage should not strand unrelated approved books.
            if isinstance(exc, discovery.TransientError) and (
                    resolving or "429" in str(exc) or (exc.retry_after or 0) > 120):
                raise CollectionError(f"{row['source']}/{row['uid']}: {exc}") from exc
            with db:
                db.execute("""INSERT OR REPLACE INTO attempts(item,turn)
                              SELECT ?,coalesce(max(turn),0)+1 FROM attempts""", (row["id"],))
                db.execute("UPDATE items SET state=?,error=? WHERE id=?",
                           (failed_state, str(exc)[:300], row["id"]))
            failed += 1
            if failed <= 5:
                print(f"{row['source']}/{row['uid']}: {exc}", file=sys.stderr)
        done = succeeded + failed
        if done == 1 or done % 10 == 0 or done == total:
            eta = round((time.monotonic() - started) * max(0, total - done) / done)
            print(f"completed={succeeded} failed={failed} eta_seconds={eta}", file=sys.stderr, flush=True)
    return {"succeeded": succeeded, "failed_this_run": failed}


def export(db, args):
    # Group *only* the export, so alternative copies remain recoverable.
    condition = "1" if args.state == "all" else "state=:state"
    if args.unique:
        key = "edition"
        if args.state == "ready":
            condition += " AND edition NOT IN (SELECT edition FROM items WHERE state IN ('approved','downloaded','admitted'))"
        if args.state in ("downloaded", "admitted"):
            key = "sha256"
        if args.state == "downloaded":
            condition += " AND sha256 NOT IN (SELECT sha256 FROM items WHERE state='admitted')"
        condition = f"id IN (SELECT min(id) FROM items WHERE {condition} GROUP BY {key})"
    selected = db.execute(f"SELECT * FROM items WHERE ({condition}) AND id>:after ORDER BY id LIMIT :n",
                          {"state": args.state, "n": args.limit, "after": args.after_id})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    count = failed = 0
    last = args.after_id
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        for row in selected:
            last = row["id"]
            path = None
            if row["state"] in ("downloaded", "admitted"):
                try:
                    path = str(transfer.verified_path(row, args.workspace))
                except (CollectionError, OSError, ValueError):
                    failed += 1
                    print(f"omitted invalid file: {row['source']}/{row['uid']}", file=sys.stderr)
                    continue
            topics = db.execute("""SELECT label,query,profile FROM hits JOIN jobs ON jobs.id=hits.job
                                   WHERE item=? ORDER BY job""", (row["id"],))
            obj = {"record": json.loads(row["record"]), "topics": [dict(t) for t in topics],
                   "state": row["state"], "error": row["error"], "sha256": row["sha256"],
                   "path": path}
            if args.alternatives:
                obj["alternatives"] = list(alternate_records(db, row))
            if args.quality and path:
                obj["quality"] = quality.inspect_file(Path(path), obj["record"])
            stream.write(encode(obj) + "\n")
            count += 1
    return {"exported": count, "last_id": last, "failed_this_run": failed}


def reviewed(db, args):
    """Accept an explicit selection of unchanged records, binding each to evidence."""
    admitting = args.command == "admit"
    state = "downloaded" if admitting else "ready"
    count = 0
    with db, args.selection.open(encoding="utf-8-sig") as stream:
        db.execute("BEGIN IMMEDIATE")
        for n, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                entry = json.loads(line)
                record = entry["record"]
                row = db.execute("SELECT * FROM items WHERE source=? AND uid=? AND state=?",
                                 (record["source"], record["uid"], state)).fetchone()
                if not row or encode(record) != row["record"] or entry["state"] != state:
                    raise CollectionError("unknown, changed or duplicate selection")
                if admitting:
                    current = transfer.verified_path(row, args.workspace)
                    if row["sha256"] != entry["sha256"] or str(current) != entry["path"]:
                        raise CollectionError("changed download selection")
                    db.execute("UPDATE items SET state='admitted' WHERE id=?", (row["id"],))
                else:
                    review = {
                        "territory": args.territory,
                        "allowed_hosts": args.allow_host if record["source"] == "openalex" else [],
                        "access": dict(restricted=False, dark=False, borrow_only=False, drm=False),
                        "rights": {"basis": args.basis, "territories": [args.territory],
                                   "evidence_url": entry.get("evidence_url") or record["landing_url"],
                                   "reviewed_by": args.reviewer, "reviewed_on": date.today().isoformat()},
                    }
                    transfer.validate(record, review)
                    db.execute("UPDATE items SET review=?,state='approved' WHERE id=?",
                               (encode(review), row["id"]))
                count += 1
            except (KeyError, TypeError, ValueError, CollectionError, sqlite3.Error) as exc:
                raise CollectionError(f"selection line {n} rejected: {exc}") from exc
        if not count:
            raise CollectionError("empty selection")
    return {"admitted" if admitting else "approved": count}


def verify(db, args):
    checked = failed = 0
    for row in db.execute("SELECT * FROM items WHERE state IN ('downloaded','admitted')"):
        try:
            transfer.verified_path(row, args.workspace)
        except (CollectionError, OSError, ValueError):
            failed += 1
            print(f"failed verification: {row['source']}/{row['uid']}", file=sys.stderr)
        checked += 1
    if not checked:
        print("no downloaded or admitted files to verify", file=sys.stderr)
    return {"checked": checked, "failed_this_run": failed}


def status(db):
    counts = dict(db.execute("SELECT state,count(*) FROM items GROUP BY state"))
    return {"blocked_queries": db.execute("SELECT count(*) FROM job_errors").fetchone()[0],
            "records": sum(counts.values()), "states": counts,
            "sources": dict(db.execute("SELECT source,count(*) FROM items GROUP BY source")),
            "edition_groups": db.execute("SELECT count(DISTINCT edition) FROM items").fetchone()[0],
            "unique_files": db.execute("SELECT count(DISTINCT sha256) FROM items").fetchone()[0],
            "pages": db.execute("SELECT coalesce(sum(pages),0) FROM jobs").fetchone()[0]}


def positive(value):
    number = int(value)
    if not 1 <= number <= 2**31 - 1:
        raise argparse.ArgumentTypeError("expected a positive 32-bit integer")
    return number


def main(argv=None):
    parser = argparse.ArgumentParser(prog="civenthra-bulk", description=__doc__)
    parser.add_argument("--workspace", type=Path, default=Path("staging/bulk"))
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("harvest", help="commit metadata pages and cursors")
    p.add_argument("--source", choices=("ia", "openalex"), required=True)
    terms = p.add_mutually_exclusive_group(required=True)
    terms.add_argument("--stem", action="store_true", help="all 803 bundled subject pairs")
    terms.add_argument("--query", action="append", help="one phrase, repeatable")
    p.add_argument("--profile", choices=("ten", "opensource", "all"), default="ten", help="IA collections")
    p.add_argument("--page-size", type=positive, default=100)
    p.add_argument("--pages-per-query", type=positive, default=3, help="cumulative per query")
    p.add_argument("--max-pages", type=positive, default=1, help="this invocation")
    for name, help_text in (("resolve", "inspect IA items for exact text files"),
                            ("fetch", "download approved files into quarantine")):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("--limit", type=positive, default=10)
        p.add_argument("--retry", action="store_true", help="only retry prior failures")
        if name == "fetch":
            p.add_argument("--reserve-mib", type=positive, default=256, help="retain free space after each file")
            p.add_argument("--fallback", action="store_true", help="prefer approved copies with the same DOI on failure")
            p.add_argument("--max-bytes", type=positive, default=DEFAULT_MAX_BYTES)
    p = sub.add_parser("export", help="write a new local JSONL selection")
    p.add_argument("--state", default="ready", choices=("ready", "pending", "no_pdf", "unresolved",
                                                       "approved", "failed", "downloaded", "admitted", "all"))
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--quality", action="store_true", help="sample verified files for text and format warnings")
    p.add_argument("--alternatives", action="store_true", help="include alternate locations and edition matches")
    p.add_argument("--after-id", type=positive, default=0, help="resume after last_id from a previous export")
    p.add_argument("--unique", action="store_true", help="one candidate per edition group")
    p.add_argument("--limit", type=positive, default=100000)
    for name in ("admit", "approve"):
        p = sub.add_parser(name, help="accept a reviewed selection for " +
                           ("the local library" if name == "admit" else "download"))
        p.add_argument("selection", type=Path)
        p.add_argument("--confirm-reviewed", action="store_true", required=True,
                       help="confirm individual review of every selected file")
        if name == "approve":
            p.add_argument("--territory", required=True)
            p.add_argument("--basis", choices=sorted(RIGHTS_BASES), required=True)
            p.add_argument("--reviewer", required=True)
            p.add_argument("--allow-host", action="append", default=[], help="exact PDF host, repeatable")
    p = sub.add_parser("review", help="create a private offline browser review desk from an export")
    p.add_argument("selection", type=Path)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--lang", choices=("zh-CN", "en"), default="zh-CN")
    p = sub.add_parser("switch", help="choose another discovered OpenAlex location for a fresh review")
    p.add_argument("uid")
    p.add_argument("--url", required=True, help="alternate URL from this work's export")
    sub.add_parser("verify", help="recheck local downloads and receipts without network")
    sub.add_parser("status", help="report counts without network")
    args = parser.parse_args(argv)
    commands = {"switch": switch_location, "harvest": harvest, "resolve": process, "fetch": process, "approve": reviewed,
                "admit": reviewed, "verify": verify, "export": export}
    if args.command == "review":
        try:
            count = write_review(args.selection, args.output, lang=args.lang)
            print(encode({"rows": count, "output": str(args.output)}))
            return 0
        except (CollectionError, OSError, ValueError) as exc:
            parser.exit(2, f"review stopped: {exc}\\n")
    if args.command != "harvest" and not (args.workspace / "catalog.sqlite3").is_file():
        parser.error("no catalog here; check --workspace or run harvest first")
    if args.command == "harvest" and args.page_size > 100:
        parser.error("--page-size must be between 1 and 100")
    try:
        with ExitStack() as stack:
            db = stack.enter_context(closing(connect(args.workspace)))
            if args.command not in ("status", "verify", "export"):
                # A separate SQLite transaction holds a crash-safe writer lock even
                # while the catalog commits each page/file. Readers can still inspect it.
                lock = stack.enter_context(closing(sqlite3.connect(
                    args.workspace / "writer.sqlite3", timeout=0)))
                lock.execute("BEGIN IMMEDIATE")
            result = commands[args.command](db, args) if args.command != "status" else {}
            print(encode({**status(db), "free_mib": shutil.disk_usage(args.workspace).free // 1024**2, **result}))
            return 1 if result.get("failed_this_run") or result.get("checked") == 0 else 0
    except (CollectionError, OSError, ValueError, sqlite3.Error) as exc:
        parser.exit(2, f"bulk operation stopped: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
