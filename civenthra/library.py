"""Local chapter catalog and search. Only explicitly admitted items may enter."""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from contextlib import ExitStack, closing
from pathlib import Path

from . import bulk, extract, library_graph, library_qa, transfer, translate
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
    queue = db.execute("""SELECT i.id FROM items i LEFT JOIN books_indexed b ON i.id=b.item
                          LEFT JOIN import_errors e ON i.id=e.item
                          WHERE i.state='admitted' AND (? IS NULL OR i.id=?)
                          AND (b.item IS NULL OR b.digest<>i.sha256 OR ?)
                          ORDER BY e.item IS NOT NULL, i.id LIMIT ?""",
                       (args.item, args.item, args.rebuild, args.limit)).fetchall()
    if args.item and not queue and not db.execute(
            "SELECT 1 FROM items WHERE id=? AND state='admitted'", (args.item,)).fetchone():
        raise CollectionError("not an admitted item")
    completed = errors = 0
    for (item,) in queue:
        row = db.execute("SELECT * FROM items WHERE id=?", (item,)).fetchone()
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
    return {"item": row["item"], "author": record.get("author", ""), "title": record["title"], "source": record["source"],
            "uid": record["uid"], "url": record["landing_url"], "sha256": row["digest"],
            "section": row["seq"], "heading": row["heading"],
            "kind": "machine_translation" if row["target"] else "original",
            "target": row["target"], "model": row["model"]}


def _ranked_rows(db, args, tokens, words, question):
    sql = f"""SELECT c.*,b.digest,i.record FROM chapter_search
            JOIN chapter_text c ON c.id=chapter_search.rowid JOIN books_indexed b ON b.item=c.item
            JOIN items i ON i.id=c.item WHERE chapter_search MATCH ? AND {CURRENT}
            AND (? IS NULL OR c.item=?) AND (?=0 OR c.target='')
            ORDER BY rank LIMIT ?"""
    scope = (args.item, args.item, int(question), args.limit)
    # Keep repeated tokens in the phrase. Only fetch the broader AND matches
    # if the phrase fails to fill the page. Both passes use the FTS rank index.
    seen = set()
    if not question and 2 <= len(tokens) <= 100:
        phrase = '"' + " ".join(tokens) + '"'
        for row in db.execute(sql, (phrase, *scope)):
            seen.add(row["id"])
            yield row
        if len(seen) >= args.limit:
            return
    query = (" OR " if question else " AND ").join('"' + word + '"' for word in words)
    for row in db.execute(sql, (query, *scope)):
        if row["id"] not in seen:
            yield row
            seen.add(row["id"])
            if len(seen) >= args.limit:
                return


def search(db, args, *, question=False):
    """Use strict full-text matching for searches and ranked terms for questions."""
    tokens = tokenize(args.query)
    words = list(dict.fromkeys(tokens))
    if not 1 <= len(words) <= 100:
        raise CollectionError("use 1 to 100 searchable terms")
    if question:
        ignored = set("what how when why who where which explain do does did is are in was the a an of to and for on".split())
        terms = [w for w in words if w not in ignored and not re.fullmatch(r"[\u3400-\u9fff]", w)]
        words = terms or words
    hits = []
    labels = {}
    for row in _ranked_rows(db, args, tokens, words, question):
        text = row["body"]
        pos = text.casefold().find(args.query.casefold())
        if pos < 0:
            folded = text.casefold()
            pos = next((loc for term in sorted(words, key=len, reverse=True)
                        if (loc := folded.find(term)) >= 0), -1)
        if question and pos < 0:
            continue
        offset = max(0, pos - 80)
        item = row["item"]
        if item not in labels:
            labels[item] = library_graph.topics(db, item)
        hits.append(dict(citation(row), topics=labels[item], excerpt=text[offset:offset+320]))
    return {"hits": hits}


def ask(db, args):
    hits = search(db, args, question=True)["hits"]
    # Refuse stale citations even if the SQLite snapshot still contains the text.
    for item in {hit["item"] for hit in hits}:
        row = db.execute("SELECT * FROM items WHERE id=?", (item,)).fetchone()
        transfer.verified_path(row, args.workspace)
    return library_qa.answer(args.query, hits, model=args.model, port=args.port, language=args.language)


def graph(db, args):
    return library_graph.graph(db, item=args.item, limit=args.limit)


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
                "search": search, "export": export, "graph": graph, "ask": ask}
    for name in commands:
        a = sub.add_parser(name)
        if name != "list":
            a.add_argument("--item", type=bulk.positive, required=name in ("translate", "export"))
        if name in ("sync", "search", "list", "graph", "ask"):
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
        if name == "ask":
            a.add_argument("--model", help="optional loopback llama.cpp alias for quote selection")
            a.add_argument("--port", type=bulk.positive, default=8080)
            a.add_argument("--language", choices=("auto", "en", "zh-CN"), default="auto")
        if name in ("search", "ask"):
            a.add_argument("query")
        if name == "list":
            a.add_argument("--after-id", type=bulk.positive, default=0)
        if name == "export":
            a.add_argument("--output", type=Path, required=True)
    args = p.parse_args(argv)
    if args.action == "ask" and args.limit > 10:
        p.error("ask accepts at most ten excerpts")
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
            # Preserve readable multilingual citations when the terminal supports UTF-8.
            utf8 = (getattr(sys.stdout, "encoding", "") or "").lower() in ("utf8", "utf-8")
            print(json.dumps(result, ensure_ascii=not utf8))
            return 1 if result.get("failed") else 0
    except (OSError, ValueError, sqlite3.Error, CollectionError) as exc:
        p.exit(2, f"library stopped: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
