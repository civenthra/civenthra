import io
import json

import pytest

from civenthra import library_qa as qa
from civenthra.collect import CollectionError


HITS = [
    {"excerpt": "The moon reflects light.", "item": 3, "section": 1, "kind": "original"},
    {"excerpt": "月球反射光线。", "item": 8, "section": 4, "kind": "machine_translation"},
]


def test_offline_extract_and_refusal(monkeypatch):
    monkeypatch.setattr(qa, "_select", lambda *args: pytest.fail("unexpected inference"))
    result = qa.answer("moon", HITS)
    assert result["mode"] == "extractive"
    assert result["answer"] == "[1] The moon reflects light.\n[2] 月球反射光线。"
    assert result["citations"][1]["kind"] == "machine_translation"
    assert qa.answer("月球", [], model="local")["mode"] == "no_evidence"
    assert qa.answer("model", [{"excerpt": "high voltage"}], model="local")["mode"] == "no_evidence"
    untrusted = dict(HITS[0], safety_review={"status": "approved_current"})
    assert qa.answer("伤口如何止血", [untrusted], model="local")["mode"] == "refused"


@pytest.mark.parametrize("bad", [None, {}, [None], [dict(source=1, quote="fabrication")],
    [dict(source=i, quote="moon") for i in [1, 1]],
    *[[dict(source=i, quote="moon")] for i in (True, -1, 0, 2, 3, "1")],
    [dict(source=1, quote=" ")], [dict(source=1, quote="moon", extra="ignored")]])
def test_bad_selection_fails_closed(monkeypatch, bad):
    monkeypatch.setattr(qa, "_select", lambda *args: bad)
    with pytest.raises(CollectionError):
        qa.answer("moon", HITS, model="local")


@pytest.mark.parametrize("status,reason", [(200, "stop"), (302, "stop"), (200, "length")])
def test_loopback_only_and_citation_mapping(monkeypatch, status, reason):
    class Connection:
        def __init__(self, host, port, timeout):
            assert (host, port, timeout) == ("127.0.0.1", 8080, 120)

        def request(self, method, path, body, headers):
            assert method == "POST" and path == "/v1/chat/completions"
            context = json.loads(json.loads(body)["messages"][1]["content"])
            assert context["excerpts"][1] == {"source": 2, "text": "月球反射光线。"}

        def getresponse(self):
            content = json.dumps({"selections": [dict(source=2, quote="月球反射光线")]})
            response = io.BytesIO(json.dumps({"choices": [{
                "finish_reason": reason, "message": {"content": content}}]}).encode())
            response.status, response.length = status, 0
            return response

        def close(self):
            pass

    monkeypatch.setattr(qa.http.client, "HTTPConnection", Connection)
    if status != 200 or reason != "stop":
        with pytest.raises(CollectionError):
            qa.answer("moon", HITS, model="local")
        return
    result = qa.answer("moon", HITS, model="local")
    assert result["mode"] == "llama.cpp"
    assert result["answer"] == "[1] 月球反射光线"
    assert result["citations"][0]["item"] == 8
