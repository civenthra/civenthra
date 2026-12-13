import pytest

from civenthra import assistant
from civenthra.collect import CollectionError
from civenthra.workspace import Records


def test_preview_is_scoped(tmp_path, monkeypatch):
    store = Records(tmp_path)
    video = tmp_path / "private.mp4"
    video.touch()
    store.log("paper notes", video)
    store.log("other")
    store.count("paper", "box", 1, 3)
    monkeypatch.setattr(assistant.library_qa, "_select", lambda *a: pytest.fail("model during preview"))
    with pytest.raises(ValueError):
        assistant.preview(store, tmp_path, "paper", set())
    rows = assistant.preview(store, tmp_path, "paper", {"journal", "supplies"}, "paper")
    assert len(rows) == 2 and rows[0][1] == "paper notes" and "Low" in rows[1][1]
    assert "private.mp4" not in str(rows) and "other" not in str(rows)


def test_books_only(tmp_path, monkeypatch):
    monkeypatch.setattr(assistant, "books", lambda *a: [
        dict(item=8, title="Study", section=2, quote="A notebook")])
    rows = assistant.preview(None, tmp_path, "notebook", {"books"})
    assert len(rows) == 1 and "Study" in rows[0][0]


def test_snapshot_and_quote(tmp_path, monkeypatch):
    store = Records(tmp_path)
    store.log("paper notes")
    rows = assistant.preview(store, tmp_path, "paper", {"journal"})
    store.log("later")
    seen = []

    def choose(q, hits, model, port):
        seen.extend(hits)
        return [{"source": 1, "quote": "paper"}]

    monkeypatch.setattr(assistant.library_qa, "_select", choose)
    assert "paper" in assistant.select("paper", rows, "local")
    assert [h["excerpt"] for h in seen] == ["paper notes"]
    monkeypatch.setattr(assistant.library_qa, "_select", lambda *a: [{"source": 1, "quote": "invented"}])
    with pytest.raises(CollectionError):
        assistant.select("paper", rows, "local")
    with pytest.raises(ValueError):
        assistant.select("paper", (), "local")


def test_local_request_contains_no_labels(monkeypatch):
    import io
    import json

    class Connection:
        def __init__(self, host, port, timeout):
            assert (host, port) == ("127.0.0.1", 8080)

        def request(self, method, path, body, headers):
            assert (method, path) == ("POST", "/v1/chat/completions")
            assert b"private-label" not in body
            content = json.loads(json.loads(body)["messages"][1]["content"])
            assert content == {"question": "Paper?", "excerpts": [{"source": 1, "text": "paper"}]}

        def getresponse(self):
            message = {"content": json.dumps({"selections": [{"source": 1, "quote": "paper"}]})}
            response = io.BytesIO(json.dumps({"choices": [{"finish_reason": "stop", "message": message}]}).encode())
            response.status, response.length = 200, 0
            return response

        def close(self):
            pass

    monkeypatch.setattr(assistant.library_qa.http.client, "HTTPConnection", Connection)
    assert "private-label" in assistant.select("Paper?", (("private-label", "paper"),), "local")
