"""Read-only evidence graphs over catalog discovery labels, not semantic claims."""
from __future__ import annotations

import json

MAX_TOPICS = 16

# Do not count translated chapters or repeated search batches as new evidence.
_VALID = """
    JOIN items i ON i.id=h.item
    JOIN books_indexed b ON b.item=i.id AND b.digest=i.sha256
    WHERE i.state='admitted' AND b.chapters>0
    AND EXISTS (SELECT 1 FROM chapter_text c WHERE c.item=i.id AND c.target='')
    AND trim(j.label)<>''
"""


def topics(db, item) -> list[str]:
    """Return the first distinct labels in lexical order for a current book."""
    return [label for (label,) in db.execute("""
        SELECT DISTINCT trim(j.label) AS label FROM hits h JOIN jobs j ON j.id=h.job
        """ + _VALID + " AND h.item=? ORDER BY label LIMIT ?", (item, MAX_TOPICS))]


def _book(db, item):
    source, uid, record, digest = db.execute(
        "SELECT source,uid,record,sha256 FROM items WHERE id=?", (item,)
    ).fetchone()
    data = json.loads(record)
    return {"id": item, "source": source, "uid": uid, "title": data["title"],
            "url": data["landing_url"], "sha256": digest}


def graph(db, *, item=None, limit=20) -> dict:
    """Rank topic pairs globally or find other books sharing an item's topics."""
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("graph limit must be 1 to 100")
    result = {"basis": "discovery_labels", "topic_cap": MAX_TOPICS, "edges": [], "nodes": []}
    edges = result["edges"]
    if item is not None:
        labels = topics(db, item)
        result.update(kind="related_books", item=item, topics=labels)
        if not labels:
            return result
        result["nodes"].append(_book(db, item))
        # Match at most 16 labels from the focus book. No all-books Cartesian join.
        matches = db.execute("""
            SELECT h.item,count(DISTINCT trim(j.label)) AS weight
            FROM jobs j JOIN hits h ON h.job=j.id
            """ + _VALID + """
            AND h.item<>? AND trim(j.label) IN (SELECT value FROM json_each(?))
            GROUP BY h.item ORDER BY weight DESC,h.item LIMIT ?
        """, (item, json.dumps(labels), limit))
        for other, weight in matches:
            shared = [value for (value,) in db.execute("""
                SELECT DISTINCT trim(j.label) AS label FROM hits h JOIN jobs j ON h.job=j.id
                WHERE h.item=? AND trim(j.label) IN (SELECT value FROM json_each(?))
                ORDER BY label""", (other, json.dumps(labels)))]
            result["nodes"].append(_book(db, other))
            edges.append({"source": item, "target": other, "weight": weight, "topics": shared})
        return result

    # Limit per-book expansion before pairing. Ranking counts indexed item IDs,
    # not unique works. Keep just one deterministic witness per pair.
    result.update(kind="topic_pairs")
    labels = set()
    witnesses = set()
    for left, right, weight, witness in db.execute("""
        WITH distinct_hits AS (
            SELECT DISTINCT h.item, trim(j.label) AS label
            FROM hits h JOIN jobs j ON j.id=h.job
            """ + _VALID + """
        ), ranked AS (
            SELECT item,label,row_number() OVER (PARTITION BY item ORDER BY label) AS n
            FROM distinct_hits
        ), bounded AS MATERIALIZED (
            SELECT item,label FROM ranked WHERE n<=?
        )
        SELECT a.label,b.label,count(*) AS weight,min(a.item)
        FROM bounded a JOIN bounded b ON a.item=b.item AND a.label<b.label
        GROUP BY a.label,b.label ORDER BY weight DESC,a.label,b.label LIMIT ?
    """, (MAX_TOPICS, limit)):
        edges.append({"source": left, "target": right, "weight": weight, "example_item": witness})
        labels.update((left, right))
        witnesses.add(witness)
    result["nodes"] = [{"id": label} for label in sorted(labels)]
    result["evidence"] = [_book(db, i) for i in sorted(witnesses)]
    return result
