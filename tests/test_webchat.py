"""Loopback-only web workflow and streaming boundaries."""
import http.client
import io
import json
import re
import threading
from contextlib import closing

import pytest

from civenthra import webchat


@pytest.fixture
def serve(tmp_path):
    with webchat.server(tmp_path) as app:
        thread = threading.Thread(target=app.serve_forever, args=(0.02,), daemon=True)
        thread.start()

        def call(path, body=None, **headers):
            with closing(http.client.HTTPConnection("127.0.0.1", app.server_port, timeout=4)) as conn:
                payload = None if body is None else json.dumps(body).encode()
                conn.request("GET" if body is None else "POST", path, payload,
                             {"Content-Type": "application/json", **headers})
                with conn.getresponse() as response:
                    return response.status, response.headers, response.read()

        try:
            yield call
        finally:
            app.shutdown()
            thread.join(timeout=2)


def token(serve):
    status, headers, page = serve("/")
    assert status == 200
    assert "connect-src 'self'" in headers["Content-Security-Policy"]
    assert headers["Cache-Control"] == "no-store"
    return {"X-Civenthra-Token": re.search(rb'name="token" content="([^"]+)"', page)[1].decode()}


def test_protected_routes(serve):
    headers = token(serve)
    assert serve("/", Host="elsewhere.example")[0] == 403
    assert serve("/api/chat", {})[0] == 403
    assert serve("/api/chat", {}, Origin="https://elsewhere.example", **headers)[0] == 403
    assert serve("/api/ask", {}, **headers)[0] == 404
    assert serve("/../config.local.json")[0] == 404
    assert serve("/api/chat", [], **headers)[0] == 400
    assert serve("/api/chat", {}, **headers, **{"Content-Type": "text/plain"})[0] == 415


def test_chat_followup(serve):
    headers = token(serve)
    body = {"question": "排队为什么是一种社会规范？", "mode": "demo"}
    status, meta, result = serve("/api/chat", body, **headers)
    assert status == 200 and "ndjson" in meta["Content-Type"]
    event, done = map(json.loads, result.splitlines())
    assert done == {"done": True} and "队尾" in event["sources"][0][1]
    body.update(topic=event["topic"], offset=0, question="给我另一个例子")
    result = serve("/api/chat", body, **headers)[2]
    assert "诊所" in json.loads(result.splitlines()[0])["sources"][0][1]


def test_unapproved_or_invalid_request_never_calls_model(monkeypatch):
    monkeypatch.setattr(webchat, "stream", lambda req: pytest.fail("unexpected request"))
    for patch in ({"mode": "cloud"}, {"confirmed": "true"}, {"confirmed": False},
                  {"attachment": "x" * 8001}, {"history": [["wrong"]]}, {"port": "65536"},
                  {"question": "急救"}, {"attachment": "饮用水"}):
        body = dict(mode="local", question="paper", confirmed=True)
        body.update(patch)
        with pytest.raises(ValueError):
            list(webchat.events(body, None))


def test_local_stream(monkeypatch):
    seen = []

    class Response(io.BytesIO):
        status = 200

    class Fake:
        def __init__(self, host, port, timeout):
            assert (host, port) == ("127.0.0.1", 8080)

        def request(self, method, path, body, headers):
            assert method == "POST" and path == "/v1/chat/completions"
            seen.append(json.loads(body))

        def getresponse(self):
            return Response(chunk("书" * 40) + chunk("末尾") + b"data: [DONE]\n\n")

        def close(self):
            pass

    monkeypatch.setattr(http.client, "HTTPConnection", Fake)
    body = dict(mode="local", question="read", confirmed=True, attachment="paper",
                history=[["first", "second"]])
    parts = list(webchat.events(body, None))
    assert len(parts) == 2 and "".join(p["text"] for p in parts) == "书" * 40 + "末尾"
    assert seen[0]["stream"] and seen[0]["messages"][-1]["content"].endswith("paper")


def chunk(content):
    return b"data: " + json.dumps({"choices": [{"delta": {"content": content}}]}).encode() + b"\n\n"


def test_malformed_and_unsafe_streams():
    for data in (chunk("first"), chunk("急") + chunk("救") + b"data: [DONE]\n",
                 b'data: {"choices":[{"delta":{"tool_calls":[{}]}}]}\n',
                 b"data: " + b"x" * 65537):
        with pytest.raises(ValueError):
            list(webchat.deltas(io.BytesIO(data)))


def test_only_bundled_assets(serve):
    for path in ("/app.js", "/app.css"):
        assert serve(path)[0] == 200
    assert serve("/LICENSE.txt")[0] == 404


def test_tool_confirmation(serve, monkeypatch, tmp_path):
    from civenthra import study_tools
    calls = []
    plan = dict(action="search", title="搜索", summary="一条")
    monkeypatch.setattr(study_tools, "plan", lambda q, w: dict(plan))
    monkeypatch.setattr(study_tools, "execute", lambda p, w: calls.append(p) or {"summary": "完成"})
    headers = token(serve)
    assert serve("/api/tools", {"question": "搜索书库 月球"})[0] == 403

    def post(code=200, **body):
        status, _, raw = serve("/api/tools", body, **headers)
        assert status == code
        return json.loads(raw)

    def preview():
        return post(question="搜索书库 月球")["ticket"]

    ticket = preview()
    post(400, ticket=ticket, confirmed=1)
    post(400, ticket=ticket, confirmed=True, action="translate")
    post(ticket=ticket, confirmed=False)
    post(400, ticket=ticket, confirmed=True)
    ticket = preview()
    plan["summary"] = "两条"
    post(400, ticket=ticket, confirmed=True)
    assert not calls and not list(tmp_path.iterdir())
    ticket = preview()
    assert post(ticket=ticket, confirmed=True)["summary"] == "完成"
    post(400, ticket=ticket, confirmed=True)
    assert calls == [plan]


def test_tools_expire_and_default_offline(tmp_path, monkeypatch):
    session = webchat.ToolSession(tmp_path, False)
    question = {"question": "采集目录 光学"}
    assert "--allow-catalog" in session.request(question)["summary"]
    enabled = webchat.ToolSession(tmp_path, True)
    ticket = enabled.request(question)["ticket"]
    with pytest.raises(ValueError, match="过期"):
        session.request({"ticket": ticket, "confirmed": True})
    monkeypatch.setattr(webchat.time, "monotonic", lambda: float("inf"))
    with pytest.raises(ValueError, match="过期"):
        enabled.request({"ticket": ticket, "confirmed": True})
    assert not list(tmp_path.iterdir())


def test_role_http_isolation(serve, monkeypatch):
    requests = []

    def model(request):
        requests.append(request)
        yield json.dumps(dict(text="先到先服务", quote="排队", conflict=False), ensure_ascii=False)

    monkeypatch.setattr(webchat, "stream", model)
    start = dict(question="排队", source="demo", roles=["research", "check"],
                 budget=2, model="local", port=8080)
    headers = token(serve)
    assert serve("/api/roles", start)[0] == 403

    def post(body, code=200):
        status, _, data = serve("/api/roles", body, **headers)
        assert status == code
        return json.loads(data)

    preview = post(start)
    assert preview["status"] == "preview" and preview["used"] == 0
    assert preview["sources"] and not requests
    step = dict(ticket=preview["ticket"], confirmed=True)
    post(dict(step, model="other"), 400)
    assert not requests
    first = post(step)
    assert first["next"] == "check" and first["used"] == 1
    post(step, 400)
    assert len(requests) == 1
    final = post(dict(ticket=first["ticket"], confirmed=True))
    assert final["status"] == "done" and len(final["results"]) == len(requests) == 2
    assert not final.get("ticket")
    assert all(r.port == 8080 and r.model == "local" for r in requests)


def test_private_graph_http(serve, tmp_path, monkeypatch):
    headers = token(serve)
    path = "/api/memory"
    assert serve(path, {"op": "list"})[0] == 403
    assert serve(path, **headers)[0] == 404

    def post(code=200, **body):
        status, response_headers, raw = serve(path, body, **headers)
        assert status == code
        assert response_headers["Cache-Control"] == "no-store"
        return json.loads(raw)

    item = dict(left="排队观察笔记", leftType="书籍", relation="举例说明", right="私人概念甲",
                rightType="概念", label="原创示例 § 1", quote="先到先服务")
    post(400, op="save", item=item, confirmed=False)
    assert not post(op="list")["items"] and not list(tmp_path.iterdir())
    saved, = post(op="save", confirmed=True, item=item)["items"]
    assert post(op="export")["items"] == [saved]
    sent = []

    def model(request):
        sent.append(request.preview())
        yield "仅使用问题"

    monkeypatch.setattr(webchat, "stream", model)
    status, _, data = serve("/api/chat", dict(mode="local", question="排队", confirmed=True,
                                               model="local", port=8080), **headers)
    assert status == 200 and len(sent) == 1 and item["right"] not in sent[0]
    assert item["right"] not in str(list(webchat.events(dict(mode="demo", question="排队"), tmp_path)))
    changed, = post(op="save", confirmed=True, item=dict(saved, right="私人概念乙"))["items"]
    post(400, op="delete", confirmed=True, id=saved["id"], version=saved["version"])
    assert post(op="rebuild")["items"] == [changed]
    post(op="delete", confirmed=True, id=changed["id"], version=changed["version"])
    for op in ("list", "rebuild", "export"):
        snapshot = post(op=op)
        assert snapshot["items"] == [] and snapshot["nodes"] == snapshot["links"] == 0


def test_classroom_token_and_no_model(serve, tmp_path, monkeypatch):
    monkeypatch.setattr(webchat, "stream", lambda _: pytest.fail("unexpected model call"))
    body = dict(op="open", item=0, section=1)
    assert serve("/api/classroom", body)[0] == 403
    headers = token(serve)
    status, response, raw = serve("/api/classroom", body, **headers)
    assert status == 200 and response["Cache-Control"] == "no-store"
    assert json.loads(raw)["exercises"]
    assert serve("/api/classroom", dict(body, model="local"), **headers)[0] == 400
    assert not list(tmp_path.iterdir())


def test_private_life_data_stays_out_of_chat(serve, monkeypatch, tmp_path):
    headers = token(serve)
    route = "/api/life"
    body = dict(op="log", note="未公开的日记内容", confirmed=True)
    assert serve(route, body)[0] == 403
    assert serve(route, dict(body, confirmed=False), **headers)[0] == 400
    assert not list(tmp_path.iterdir())
    status, response, raw = serve(route, body, **headers)
    assert status == 200 and response["Cache-Control"] == "no-store"
    assert json.loads(raw)["notes"][0]["note"] == body["note"]
    calls = []

    def model(request):
        calls.append(request.preview())
        yield "示例回答"

    monkeypatch.setattr(webchat, "stream", model)
    assert not calls
    serve("/api/chat", dict(mode="local", question="排队", confirmed=True), **headers)
    assert len(calls) == 1 and body["note"] not in calls[0]
    assert not json.loads(serve("/api/memory", {"op": "list"}, **headers)[2])["items"]


def test_english_preview(serve):
    headers = token(serve)
    body = dict(mode="demo", locale="en", question="Why is queuing a social norm?")

    def ask():
        status, _, raw = serve("/api/chat", body, **headers)
        assert status == 200
        return json.loads(raw.splitlines()[0])

    first = ask()
    assert "A queue" in first["sources"][0][1]
    body.update(topic=first["topic"], question="Another example")
    assert "clinic" in ask()["sources"][0][1]
    body.update(question="What happens when someone cuts in line?")
    assert "bus stop" in ask()["sources"][0][1]
    body.update(locale="unsupported")
    assert json.loads(serve("/api/chat", body, **headers)[2].splitlines()[0])["error"] == (
        "Unsupported interface language."
    )


@pytest.mark.parametrize("locale", ["zh-CN", "en"])
def test_preserve_bilingual_source(monkeypatch, tmp_path, locale):
    hit = dict(item=1, title="书", section=1, heading="Chapter", quote="原文 Solar")
    monkeypatch.setattr(webchat.conversation.assistant, "books", lambda *_: [hit])
    body = dict(mode="library", question="Solar", locale=locale)
    result = next(webchat.events(body, tmp_path))
    assert result["sources"][0][1] == hit["quote"]
    assert "书" in result["sources"][0][0]


def test_english_tool_preview_and_cancel(serve):
    def post(body):
        status, _, raw = serve("/api/tools", body, **token(serve))
        assert status == 200
        return json.loads(raw)

    preview = post({"question": "Search library Moon"})
    assert "Read only" in preview["summary"]
    assert "Cancelled" in post(dict(ticket=preview["ticket"], confirmed=False))["summary"]
