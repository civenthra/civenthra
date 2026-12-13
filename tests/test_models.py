"""No external requests or credentials required."""
import io
import json

import pytest

from civenthra import models as m


def test_opt_in(monkeypatch):
    monkeypatch.delenv("CIVENTHRA_ENABLE_DEEPSEEK", raising=False)
    with pytest.raises(ValueError):
        m.prepare(m.CLOUD, "demo", "", "test")


@pytest.mark.parametrize("port", ["0", "99999", "https://example.org", "1/x", "-1"])
def test_local_port(port):
    with pytest.raises(ValueError):
        m.prepare(m.LOCAL, "test", port, "test")


def test_context():
    pairs = [(str(i), "sample") for i in range(6)]
    req = m.prepare(m.LOCAL, "test", 8080, "hello", pairs)
    assert req.messages[1] == ("user", "3") and len(req.messages) == 8
    assert "127.0.0.1:8080" in req.destination
    with pytest.raises(ValueError):
        m.prepare(m.LOCAL, "test", 8080, "hello", [("text", "x" * 12000)])


def test_no_fallback(monkeypatch):
    monkeypatch.setattr(m.http.client, "HTTPSConnection", lambda *a, **k: pytest.fail("cloud"))
    for error in (TimeoutError, ConnectionRefusedError):
        def fail(*args, **kwargs):
            raise error()
        monkeypatch.setattr(m.http.client.HTTPConnection, "request", fail)
        with pytest.raises(ValueError, match="未自动"):
            m.generate(m.prepare(m.LOCAL, "demo", 8080, "test"))


@pytest.mark.parametrize("status", [200, 302, 400, 401, 403, 413, 429, 500])
def test_cloud_snapshot(monkeypatch, status):
    monkeypatch.setenv("CIVENTHRA_ENABLE_DEEPSEEK", "1")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "dummy")
    sent = []

    class Stub:
        def __init__(self, host, timeout):
            assert host == "api.deepseek.com"

        def request(self, method, path, body, headers):
            assert method == "POST" and path == "/chat/completions"
            assert headers["Authorization"] == "Bearer dummy"
            sent.append(json.loads(body))

        def getresponse(self):
            body = dict(choices=[dict(message=dict(content="Hello"), finish_reason="stop")])
            stream = io.BytesIO(json.dumps(body).encode())
            stream.status = status
            return stream

        def close(self):
            pass

    monkeypatch.setattr(m.http.client, "HTTPSConnection", Stub)
    req = m.prepare(m.CLOUD, "demo", "", "hello", [("SECRET", "private")])
    assert "SECRET" not in req.preview()
    if status == 200:
        assert m.generate(req) == "Hello"
    else:
        with pytest.raises(ValueError, match=str(status)):
            m.generate(req)
    assert len(sent) == 1 and len(sent[0]["messages"]) == 2
    assert "private" not in str(sent)
    monkeypatch.delenv("CIVENTHRA_ENABLE_DEEPSEEK")
    with pytest.raises(ValueError):
        m.generate(req)
    assert len(sent) == 1
