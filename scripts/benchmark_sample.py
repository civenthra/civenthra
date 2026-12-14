"""Benchmark authorized UTF-8 TXT prefixes locally. Run with python -m scripts.benchmark_sample."""
import argparse
import codecs
import hashlib
import json
import math
import os
import sqlite3
import stat
import time
from contextlib import closing
from pathlib import Path

from civenthra import bulk, library
from civenthra.textutil import tokenize

PREFIX = 32 * 1024


def _regular(path):
    info = path.lstat()
    return not (stat.S_ISLNK(info.st_mode) or
                getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _samples(root, limit):
    seen = set()
    attempts = 0
    for folder, dirs, files in os.walk(root):
        base = Path(folder)
        dirs[:] = sorted(d for d in dirs if _regular(base / d))
        for name in sorted(files):
            path = base / name
            if path.suffix.lower() != ".txt":
                continue
            try:
                if not _regular(path) or not path.is_file() or path.stat().st_size < PREFIX:
                    continue
                attempts += 1
                if attempts > limit * 10:
                    return
                with path.open("rb") as stream:
                    data = stream.read(PREFIX)
                if len(data) != PREFIX or b"\0" in data:
                    continue
                text = codecs.getincrementaldecoder("utf-8-sig")().decode(data)
            except (UnicodeError, OSError):
                continue
            digest = hashlib.sha256(data).hexdigest()
            if digest in seen:
                continue
            terms = [term for term in tokenize(text) if 1 < len(term) <= 40]
            if len(terms) < 16:
                continue
            seen.add(digest)
            mid = len(terms) // 2
            yield digest, text, " ".join(terms[mid:mid + 8])
            if len(seen) >= limit:
                return


def run(root, limit):
    if not 1 <= limit <= 100 or not _regular(root) or not root.is_dir():
        raise ValueError
    start = time.perf_counter()
    samples = list(_samples(root, limit))
    scan = time.perf_counter() - start
    if not samples:
        raise ValueError
    with closing(sqlite3.connect(":memory:")) as db:
        db.row_factory = sqlite3.Row
        db.executescript("PRAGMA temp_store=MEMORY;" + bulk.SCHEMA + library.SCHEMA)
        start = time.perf_counter()
        with db:
            for item, (digest, body, _) in enumerate(samples, 1):
                record = dict(title="", source="sample", uid=str(item), landing_url="")
                db.execute("""INSERT INTO items(id,source,uid,record,edition,state,sha256)
                              VALUES(?,'sample',?,?,?,'admitted',?)""",
                           (item, str(item), json.dumps(record), str(item), digest))
                db.execute("INSERT INTO books_indexed VALUES(?,?,'prefix',1)", (item, digest))
                library.add(db, item, 1, "", body)
        index = time.perf_counter() - start
        times = []
        misses = unmatched = 0
        for item, (_, _, query) in enumerate(samples, 1):
            args = argparse.Namespace(query=query, item=None, limit=5)
            start = time.perf_counter()
            hits = library.search(db, args)["hits"]
            times.append((time.perf_counter() - start) * 1000)
            if not any(hit["item"] == item for hit in hits):
                misses += 1
                # Diagnose separately, outside the timed top-five query.
                args.item = item
                unmatched += not library.search(db, args)["hits"]
    times.sort()
    return dict(samples=len(samples), prefix_bytes=PREFIX, scan_seconds=round(scan, 4),
                index_seconds=round(index, 4), queries=len(times), top5_misses=misses,
                below_top5=misses - unmatched, unmatched=unmatched,
                p50_ms=round(times[math.ceil(len(times) * .5) - 1], 4),
                p95_ms=round(times[math.ceil(len(times) * .95) - 1], 4))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--limit", type=int, default=100)
    args = parser.parse_args(argv)
    try:
        result = run(args.folder, args.limit)
    except (ValueError, OSError, sqlite3.Error):
        print(json.dumps({"error": "Check folder, eligible TXT files and limit (1-100)."}))
        return 2
    print(json.dumps(result))
    return int(result["top5_misses"] > 0 or result["samples"] < args.limit)


if __name__ == "__main__":
    raise SystemExit(main())
