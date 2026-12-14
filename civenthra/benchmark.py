"""Offline benchmark of library indexing and search on short synthetic chapters."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import random
import sqlite3
import tempfile
import time
from contextlib import closing
from pathlib import Path

from . import bulk, library

SIZES = (1000, 10000, 100000)
TOPICS = ("orbit", "geology", "optics", "ecology", "数学", "物理", "地理", "历史")


def _index(db, size):
    for item in range(1, size + 1):
        topic = TOPICS[item % len(TOPICS)]
        title = f"Synthetic chapter {item}"
        body = f"{topic} {item} — a short example for offline search. 离线检索样本。"
        digest = hashlib.sha256(body.encode()).hexdigest()
        record = dict(title=title, source="synthetic", uid=str(item), landing_url="")
        db.execute("""INSERT INTO items(id,source,uid,record,edition,state,sha256)
                      VALUES(?,?,?,?,?,'admitted',?)""",
                   (item, "synthetic", str(item), json.dumps(record), str(item), digest))
        db.execute("INSERT INTO books_indexed VALUES(?,?,'synthetic',1)", (item, digest))
        library.add(db, item, 1, title, body)


def run(size):
    """Measure one fresh catalog. Include fixture creation and commit in index time."""
    if not 24 <= size <= max(SIZES):
        raise ValueError("size must be between 24 and 100000")
    with tempfile.TemporaryDirectory() as folder, closing(bulk.connect(Path(folder))) as db:
        db.executescript(library.SCHEMA)
        start = time.perf_counter()
        with db:
            _index(db, size)
        index_seconds = time.perf_counter() - start
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()
        timings = []
        failures = 0
        rng = random.Random(42)
        for i in range(80):
            slot = (i // 2) % len(TOPICS)
            topic = TOPICS[slot]
            item = rng.randrange(slot or len(TOPICS), size + 1, len(TOPICS))
            query = topic if i % 2 else f"{topic} {item}"
            args = argparse.Namespace(query=query, item=None, limit=3)
            start = time.perf_counter()
            hits = library.search(db, args)["hits"]
            timings.append((time.perf_counter() - start) * 1000)
            ids = [hit["item"] for hit in hits]
            if i % 2:
                valid = len(set(ids)) == 3 and all(n % len(TOPICS) == slot for n in ids)
            else:
                valid = ids == [item]
            failures += int(not valid)
        timings.sort()
        return {
            "records": size, "index_seconds": round(index_seconds, 4),
            "database_bytes": (Path(folder) / "catalog.sqlite3").stat().st_size,
            "queries": len(timings), "failures": failures,
            "p50_ms": round(timings[math.ceil(len(timings) * .50) - 1], 4),
            "p95_ms": round(timings[math.ceil(len(timings) * .95) - 1], 4),
        }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", nargs="+", type=int, choices=SIZES, default=SIZES)
    args = parser.parse_args(argv)
    results = [run(size) for size in args.sizes]
    print(json.dumps({
        "system": platform.system(), "architecture": platform.machine(),
        "logical_cpus": os.cpu_count(), "python": platform.python_version(),
        "sqlite": sqlite3.sqlite_version, "results": results,
    }, indent=2))
    return int(any(result["failures"] for result in results))


if __name__ == "__main__":
    raise SystemExit(main())
