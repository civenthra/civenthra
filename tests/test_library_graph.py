import json
from contextlib import closing

import pytest

from civenthra import bulk, library, library_graph


@pytest.fixture
def db(tmp_path):
    with closing(bulk.connect(tmp_path)) as db:
        db.executescript(library.SCHEMA)
        labels = ["A", "B", "A", "C", "D", "  "] + [f"X{n:02d}" for n in range(25)]
        db.executemany("INSERT INTO jobs(id,label) VALUES(?,?)", enumerate(labels, 1))
        for i in range(1, 9):
            state = "downloaded" if i == 4 else "admitted"
            record = json.dumps({"title": f"Title {i}", "landing_url": "https://example.org"})
            db.execute("""INSERT INTO items(id,source,uid,record,edition,state,sha256)
                          VALUES(?,'ia',?,?,'edition',?,?)""", (i, str(i), record, state, str(i)))
            db.execute("INSERT INTO books_indexed VALUES(?,?,?,1)",
                       (i, "wrong" if i == 5 else str(i), "auto"))
            library.add(db, i, 1, "Title", "private text", target="en" if i == 6 else "")
        for item, jobs in [(1, [1, 2, 3, 4, 6]), (2, [1, 2, 3]), (3, [1, 5]),
                           (4, [1, 2]), (5, [1, 2]), (6, [1, 2]), (7, range(7, 32))]:
            db.executemany("INSERT INTO hits(job,item) VALUES(?,?)", [(j, item) for j in jobs])
        db.commit()
        db.execute("PRAGMA query_only=ON")
        yield db


def test_weight_is_distinct_current_items_and_bound_witness(db):
    graph = library_graph.graph(db, limit=1)
    assert graph["edges"] == [{"source": "A", "target": "B", "weight": 2, "example_item": 1}]
    assert graph["nodes"] == [{"id": "A"}, {"id": "B"}]
    assert graph["evidence"][0]["uid"] == "1"
    assert "private text" not in json.dumps(graph)


def test_shared_topics_and_order(db):
    assert library_graph.topics(db, 1) == ["A", "B", "C"]
    graph = library_graph.graph(db, item=1)
    assert [n["id"] for n in graph["nodes"]] == [1, 2, 3]
    assert graph["edges"] == [
        {"source": 1, "target": 2, "weight": 2, "topics": ["A", "B"]},
        {"source": 1, "target": 3, "weight": 1, "topics": ["A"]}]
    assert len(library_graph.graph(db, item=1, limit=1)["edges"]) == 1
    for i in (4, 5, 6, 8, 999):
        assert library_graph.graph(db, item=i)["nodes"] == []


def test_bounds_and_stability(db):
    assert library_graph.topics(db, 7) == [f"X{n:02d}" for n in range(16)]
    assert library_graph.graph(db) == library_graph.graph(db)
    for invalid in (-1, 0, 101, True):
        with pytest.raises(ValueError):
            library_graph.graph(db, limit=invalid)
