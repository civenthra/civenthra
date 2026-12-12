"""Local chapter catalog and search. Only explicitly admitted items may enter."""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from contextlib import ExitStack, closing
from pathlib import Path

from . import bulk, extract, transfer, translate
from .collect import CollectionError
from .textutil import tokenize

SCHEMA = """
CREATE TABLE IF NOT EXISTS books_indexed (
 item INTEGER PRIMARY KEY, digest TEXT NOT NULL, method TEXT NOT NULL, chapters INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS chapter_text (
 id INTEGER PRIMARY KEY, item INTEGER NOT NULL, seq INTEGER NOT NULL,
 heading TEXT NOT NULL, body TEXT NOT NULL, target TEXT NOT NULL, model TEXT NOT NULL,
 UNIQUE(item,seq,target,model)
);
CREATE VIRTUAL TABLE IF NOT EXISTS chapter_search USING fts5(terms);
CREATE TRIGGER IF NOT EXISTS clear_terms AFTER DELETE ON chapter_text
 BEGIN DELETE FROM chapter_search WHERE rowid=old.id; END;
CREATE TABLE IF NOT EXISTS import_errors (item INTEGER PRIMARY KEY, message TEXT);
"""
CURRENT = """i.state='admitted' AND i.sha256=b.digest"""


def add(db, item, seq, heading, body, target="", model=""):
    if not body.strip():
        raise CollectionError("empty chapter")
    row = db.execute("INSERT INTO chapter_text(item,seq,heading,body,target,model) VALUES(?,?,?,?,?,?)",
                     (item, seq, heading, body, target, model))
    terms = " ".join(tokenize(heading + "\n" + body))
    db.execute("INSERT INTO chapter_search(rowid,terms) VALUES(?,?)", (row.lastrowid, terms))


def sync(db, args):
    method = f"{args.engine}/{args.ocr}/{args.language}"
    if args.rebuild and not args.item:
        raise CollectionError("rebuild requires --item and replaces its derived translations")
    queue = db.execute("""SELECT i.* FROM items i LEFT JOIN books_indexed b ON i.id=b.item
                          LEFT JOIN import_errors e ON i.id=e.item
                          WHERE i.state='admitted' AND (? IS NULL OR i.id=?)
                          AND (b.item IS NULL OR b.digest<>i.sha256 OR ?)
                          ORDER BY e.item IS NOT NULL, i.id LIMIT ?""",
                       (args.item, args.item, args.rebuild, args.limit)).fetchall()
    if args.item and not queue and not db.execute(
            "SELECT 1 FROM items WHERE id=? AND state='admitted'", (args.item,)).fetchone():
        raise CollectionError("not an admitted item")
    completed = errors = 0
    for row in queue:
        item = row["id"]
        try:
            path = transfer.verified_path(row, args.workspace)
            with db:
                db.execute("DELETE FROM chapter_text WHERE item=?", (item,))
                n = 0
                for n, (heading, body) in enumerate(extract.iter_chapters(
                        path, ocr=args.ocr, language=args.language, engine=args.engine), 1):
                    add(db, item, n, heading, body)
                if not n:
                    raise CollectionError("empty book")
                db.execute("INSERT OR REPLACE INTO books_indexed VALUES(?,?,?,?)",
                           (item, row["sha256"], method, n))
                db.execute("DELETE FROM import_errors WHERE item=?", (item,))
            completed += 1
        except (OSError, ValueError, CollectionError) as exc:
            errors += 1
            print(f"item {item}: {exc}", file=sys.stderr)
            with db:
                db.execute("INSERT OR REPLACE INTO import_errors VALUES(?,?)", (item, str(exc)[:300]))
    return {"indexed": completed, "failed": errors}


def book(db, args):
    row = db.execute(f"""SELECT i.* FROM items i JOIN books_indexed b ON b.item=i.id
                         WHERE i.id=? AND {CURRENT}""", (args.item,)).fetchone()
    if row is None:
        raise CollectionError("unknown item or not yet indexed")
    transfer.verified_path(row, args.workspace)
    return row


def translate_book(db, args):
    row = book(db, args)
    if not args.model.strip() or not args.target.strip():
        raise CollectionError("model and target are required")
    count = 0
    for chapter in db.execute("""SELECT c.* FROM chapter_text c
                    WHERE c.item=? AND c.target='' AND NOT EXISTS (
                       SELECT 1 FROM chapter_text t WHERE t.item=c.item AND t.seq=c.seq
                       AND t.target=? AND t.model=?) ORDER BY c.seq""",
                              (row["id"], args.target, args.model)):
        body = translate.translate_chapter(chapter["body"], target=args.target,
                                           model=args.model, port=args.port)
        with db:
            add(db, row["id"], chapter["seq"], chapter["heading"], body, args.target, args.model)
        count += 1
        print(f"item {row['id']} translated section {chapter['seq']}", file=sys.stderr)
    return {"translated": count, "target": args.target, "model": args.model}


def citation(row):
    record = json.loads(row["record"])
    return {"item": row["item"], "title": record["title"], "source": record["source"],
            "uid": record["uid"], "url": record["landing_url"], "sha256": row["digest"],
            "section": row["seq"], "heading": row["heading"],
            "kind": "machine_translation" if row["target"] else "original",
            "target": row["target"], "model": row["model"]}


def search(db, args):
    words = list(dict.fromkeys(tokenize(args.query)))
    if not 1 <= len(words) <= 100:
        raise CollectionError("use 1 to 100 searchable terms")
    query = " AND ".join('"' + word + '"' for word in words)
    hits = []
    for row in db.execute(f"""SELECT c.*,b.digest,i.record FROM chapter_search
            JOIN chapter_text c ON c.id=chapter_search.rowid JOIN books_indexed b ON b.item=c.item
            JOIN items i ON i.id=c.item WHERE chapter_search MATCH ? AND {CURRENT}
            AND (? IS NULL OR c.item=?) ORDER BY rank LIMIT ?""",
                          (query, args.item, args.item, args.limit)):
        text = row["body"]
        pos = text.casefold().find(args.query.casefold())
        offset = max(0, (pos if pos >= 0 else text.casefold().find(words[0])) - 80)
        hits.append(dict(citation(row), excerpt=text[offset:offset+320]))
    return {"hits": hits}


def export(db, args):
    row = book(db, args)
    target, model = args.target, args.model
    if bool(target) != bool(model):
        raise CollectionError("provide target and model together")
    count = db.execute("SELECT chapters FROM books_indexed WHERE item=?", (row["id"],)).fetchone()[0]
    key = (row["id"], target, model)
    if db.execute("SELECT count(*) FROM chapter_text WHERE item=? AND target=? AND model=?", key).fetchone()[0] != count:
        raise CollectionError("translation missing or incomplete; resume before export")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8", newline="\n") as output:
        for entry in db.execute("""SELECT c.*,b.digest,i.record FROM chapter_text c
                JOIN books_indexed b ON b.item=c.item JOIN items i ON i.id=c.item
                WHERE c.item=? AND c.target=? AND c.model=? ORDER BY c.seq""", key):
            output.write(bulk.encode(dict(citation(entry), text=entry["body"])) + "\n")
    return {"exported": count}


def listing(db, args):
    results = []
    for row in db.execute("""SELECT i.id, i.record, i.sha256, b.digest, b.chapters, e.message
                FROM items i LEFT JOIN books_indexed b ON b.item=i.id
                LEFT JOIN import_errors e ON e.item=i.id WHERE i.state='admitted'
                AND i.id>? ORDER BY i.id LIMIT ?""", (args.after_id, args.limit)):
        results.append({"item": row["id"], "title": json.loads(row["record"])["title"],
                        "indexed": row["digest"] == row["sha256"], "chapters": row["chapters"],
                        "error": row["message"]})
    return {"books": results}


def main(argv=None):
    p = argparse.ArgumentParser(prog="civenthra-library", description=__doc__)
    p.add_argument("--workspace", type=Path, default=Path("staging/bulk"))
    sub = p.add_subparsers(dest="action", required=True)
    commands = {"sync": sync, "list": listing, "translate": translate_book,
                "search": search, "export": export}
    for name in commands:
        a = sub.add_parser(name)
        if name != "list":
            a.add_argument("--item", type=bulk.positive, required=name in ("translate", "export"))
        if name in ("sync", "search", "list"):
            a.add_argument("--limit", type=bulk.positive, default=10)
        if name in ("translate", "export"):
            a.add_argument("--target", required=name == "translate", default="")
            a.add_argument("--model", required=name == "translate", default="")
        if name == "sync":
            a.add_argument("--ocr", choices=("auto", "never", "always"), default="auto")
            a.add_argument("--engine", choices=("tesseract", "rapidocr"), default="tesseract")
            a.add_argument("--language", default="eng")
            a.add_argument("--rebuild", action="store_true", help="replace derived chapters and translations")
        if name == "translate":
            a.add_argument("--port", type=bulk.positive, default=8080)
            a.add_argument("--confirm-permission", action="store_true", required=True)
        if name == "search":
            a.add_argument("query")
        if name == "list":
            a.add_argument("--after-id", type=bulk.positive, default=0)
        if name == "export":
            a.add_argument("--output", type=Path, required=True)
    args = p.parse_args(argv)
    if not (args.workspace / "catalog.sqlite3").is_file():
        p.error("missing bulk catalog; check --workspace")
    try:
        with ExitStack() as stack:
            if args.action in ("sync", "translate"):
                lock = stack.enter_context(closing(sqlite3.connect(args.workspace / "writer.sqlite3", timeout=0)))
                lock.execute("BEGIN IMMEDIATE")
                db = stack.enter_context(closing(bulk.connect(args.workspace)))
                db.executescript(SCHEMA)
            else:
                uri = (args.workspace / "catalog.sqlite3").resolve().as_uri() + "?mode=ro"
                db = stack.enter_context(closing(sqlite3.connect(uri, uri=True)))
                db.row_factory = sqlite3.Row
                db.execute("BEGIN")
                if not db.execute("SELECT 1 FROM sqlite_master WHERE name='books_indexed'").fetchone():
                    raise CollectionError("run library sync first")
            result = commands[args.action](db, args)
            print(json.dumps(result))
            return 1 if result.get("failed") else 0
    except (OSError, ValueError, sqlite3.Error, CollectionError) as exc:
        p.exit(2, f"library stopped: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
