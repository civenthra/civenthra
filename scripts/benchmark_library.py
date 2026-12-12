"""Offline synthetic FTS5 benchmark. No book files or external services."""
import argparse
import hashlib
import json
import sys
import tempfile
import time
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from civenthra import bulk, library


def run(count):
    started = time.monotonic()
    with tempfile.TemporaryDirectory() as folder, closing(bulk.connect(Path(folder))) as db:
        db.executescript(library.SCHEMA)
        db.executemany("INSERT INTO jobs(id,label) VALUES(?,?)", [(1,"Physics"),(2,"Mathematics")])
        for i in range(1, count + 1):
            record = dict(title=f"Synthetic {i}", author="Fixture", source="ia",
                          uid=f"sample{i}", landing_url="https://example.org/")
            digest = hashlib.sha256(str(i).encode()).hexdigest()
            db.execute("""INSERT INTO items(id,source,uid,record,edition,state,sha256)
                          VALUES(?,?,?,?,?,'admitted',?)""",
                       (i, "ia", record["uid"], bulk.encode(record), str(i), digest))
            db.execute("INSERT INTO books_indexed VALUES(?,?,?,?)", (i, digest, "fixture", 3))
            db.executemany("INSERT INTO hits(job,item) VALUES(?,?)", [(1, i), (2, i)])
            for seq, phrase in enumerate(("Solar orbit", "植物生态系统", "Classical mechanics"), 1):
                library.add(db, i, seq, f"Chapter {seq}", f"{phrase} sample {i}")
            if not i % 1000:
                db.commit()
        db.commit()
        indexed = time.monotonic()
        for query, section in (("Solar orbit", 1), ("生态系统", 2), ("mechanics", 3)):
            hits = library.search(db, SimpleNamespace(query=f"{query} {count}", item=None, limit=5))["hits"]
            if len(hits) != 1 or hits[0]["item"] != count or hits[0]["section"] != section:
                raise RuntimeError("unexpected citation")
        searched = time.monotonic()
        pairs = library.library_graph.graph(db, limit=1)
        if pairs["edges"][0]["weight"] != count:
            raise RuntimeError("incorrect topic edge weight")
        print(json.dumps(dict(synthetic_books=count, sections=count*3, build_seconds=round(indexed-started, 2),
                              three_searches_seconds=round(searched-indexed, 3),
                              topic_seconds=round(time.monotonic()-searched, 3),
                              storage_bytes=sum(p.stat().st_size for p in Path(folder).iterdir()))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--books", type=bulk.positive, default=1000)
    run(parser.parse_args().books)
