import hashlib
import io
import json
from pathlib import Path

import pytest

from civenthra import transfer
from civenthra.collect import CollectionError


class Reply(io.BytesIO):
    def __init__(self, body=b"sample book", status=200, url=None, **headers):
        super().__init__(body)
        self.status = status
        self.headers = headers
        self.url = url

    def geturl(self):
        return self.url


class Client:
    def __init__(self, *replies):
        self.replies = iter(replies)
        self.urls = []

    def open(self, request, timeout):
        self.urls.append(request.full_url)
        reply = next(self.replies)
        reply.url = reply.url or request.full_url
        return reply


@pytest.fixture
def ia():
    return {"source": "ia", "uid": "item", "title": "Example",
            "download_url": "https://archive.org/download/item/item_djvu.txt"}


@pytest.fixture
def oa():
    return {"source": "openalex", "uid": "W123", "title": "Example",
            "download_url": "https://books.example/item.pdf"}


@pytest.fixture
def review():
    return {
        "territory": "US",
        "allowed_hosts": [],
        "access": dict.fromkeys(("restricted", "drm", "dark", "borrow_only"), False),
        "rights": {"basis": "open-license", "territories": ["US"],
                   "evidence_url": "https://books.example/rights",
                   "reviewed_by": "reviewer", "reviewed_on": "2026-01-01"},
    }


def test_integrity_and_review_bound_resume(ia, review, tmp_path):
    final = "https://ia801234.us.archive.org/4/items/item/item_djvu.txt"
    client = Client(Reply(status=302, Location=final), Reply(**{"Content-Length": "11"}))
    receipt = transfer.fetch(ia, review, tmp_path, max_bytes=512, opener=client)
    assert client.urls == [ia["download_url"], final]
    assert receipt["sha256"] == hashlib.sha256(b"sample book").hexdigest()
    path = Path(receipt["path"])
    assert path.read_bytes() == b"sample book"
    sidecar = path.with_name("book.txt.receipt.json")
    assert json.loads(sidecar.read_text()) == receipt
    assert transfer.fetch(ia, review, tmp_path, max_bytes=512, opener=client)["resume_status"]
    with pytest.raises(CollectionError, match="review"):
        transfer.fetch(ia, dict(review, rights=dict(review["rights"], reviewed_by="changed")),
                       tmp_path, max_bytes=512, opener=client)
    path.write_bytes(b"tamper")
    with pytest.raises(CollectionError, match="SHA-256"):
        transfer.fetch(ia, review, tmp_path, max_bytes=512, opener=client)
    sidecar.unlink()
    with pytest.raises(CollectionError, match="incomplete"):
        transfer.fetch(ia, review, tmp_path, max_bytes=512, opener=client)


def test_openalex_pdf_requires_reviewed_host_and_valid_format(oa, review, tmp_path):
    with pytest.raises(CollectionError):
        transfer.validate(oa, review)
    review["allowed_hosts"] = ["books.example", "cdn.example"]
    transfer.validate(oa, review)
    for body in (b"not a pdf", b"%PDF-1.2 truncated"):
        with pytest.raises(CollectionError, match="PDF"):
            transfer.fetch(oa, review, tmp_path, max_bytes=512, opener=Client(Reply(body)))
    client = Client(Reply(status=303, Location="https://cdn.example/book"),
                    Reply(b"%PDF-1.2\nexample\n%%EOF"))
    receipt = transfer.fetch(oa, review, tmp_path, max_bytes=512, opener=client)
    assert Path(receipt["path"]).suffix == ".pdf"
    assert receipt["final_url"] == "https://cdn.example/book"


@pytest.mark.parametrize("url", [
    "https://archive.org/download/wrong/item.txt", "http://archive.org/download/item/item.txt",
    "https://archive.org/download/item/item.txt?api_key=value",
    "https://archive.org/download/item/item.txt?%74oken=value",
    "https://archive.org/download/item/a%2fb.txt", "https://archive.org/download/item/a_lcp.txt",
    "https://user@archive.org/download/item/a.txt", "https://archive.org:8443/download/item/a.txt",
])
def test_invalid_item(ia, review, url):
    with pytest.raises(CollectionError):
        transfer.validate(dict(ia, download_url=url), review)


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost", "[::1]", "10.0.0.1", "a.local",
                                  "2130706433", "*.example", "127.0.0.1.nip.io:8080"])
def test_refuse_invalid_hosts(oa, review, host):
    review["allowed_hosts"] = [host]
    with pytest.raises(CollectionError):
        transfer.validate(dict(oa, download_url=f"https://{host}/item.pdf"), review)


def test_private_dns_detected_before_connect(monkeypatch, oa, review, tmp_path):
    review["allowed_hosts"] = ["books.example"]
    monkeypatch.setattr(transfer.socket, "getaddrinfo",
                        lambda *a, **kw: [(None, None, None, None, ("192.168.1.1", 443))])
    monkeypatch.setattr(transfer.socket, "create_connection", lambda *a: pytest.fail("connected"))
    with pytest.raises(CollectionError, match="public addresses"):
        transfer.fetch(oa, review, tmp_path, max_bytes=512)


@pytest.mark.parametrize("url", [
    "https://evil.archive.org/download.txt", "https://evil.example/",
    "http://ia801234.us.archive.org/", "https://archive.org/file?signature=secret",
])
def test_unsafe_redirect_is_never_contacted(ia, review, tmp_path, url):
    client = Client(Reply(status=302, Location=url))
    with pytest.raises(CollectionError):
        transfer.fetch(ia, review, tmp_path, max_bytes=512, opener=client)
    assert client.urls == [ia["download_url"]]


@pytest.mark.parametrize("reply", [
    Reply(b"<html>login</html>"), Reply(b"\xff\xfe"), Reply(b"\x00"), Reply(b" \n"),
    Reply(b""), Reply(b"warning", **{"Content-Type": "text/html"}),
    Reply(b"small", **{"Content-Length": "8"}), Reply(b"sample", status=206),
    Reply(b"b" * 513), Reply(url="https://unknown.example/"),
])
def test_invalid_response_leaves_no_partial_file(ia, review, tmp_path, reply):
    with pytest.raises(CollectionError):
        transfer.fetch(ia, review, tmp_path, max_bytes=512, opener=Client(reply))
    assert not any(p.is_file() for p in tmp_path.rglob("*"))


def test_bad_review_fails_before_network(ia, review, tmp_path):
    client = Client()
    for bad in (None, {}, dict(review, territory="GB"),
                dict(review, access=dict(review["access"], borrow_only=True))):
        with pytest.raises(CollectionError):
            transfer.fetch(ia, bad, tmp_path, max_bytes=512, opener=client)
    assert not client.urls


def test_tls_connection_uses_verified_address_and_original_hostname(monkeypatch, ia, review, tmp_path):
    class Wire(io.BytesIO):
        def sendall(self, data):
            assert data.startswith(b"GET /download/item/item_djvu.txt HTTP/1.1")
            assert b"Host: archive.org" in data

        def makefile(self, mode):
            return io.BytesIO(b"HTTP/1.1 200 OK\r\nContent-Length: 4\r\n\r\nbook")

    class Context:
        verify_mode = transfer.ssl.CERT_REQUIRED
        check_hostname = True

        def wrap_socket(self, sock, *, server_hostname):
            assert self.minimum_version == transfer.ssl.TLSVersion.TLSv1_2
            assert server_hostname == "archive.org"
            return sock

    def connect(address, timeout):
        assert address == ("1.1.1.1", 443)
        return Wire()

    monkeypatch.setattr(transfer.socket, "getaddrinfo",
                        lambda *a, **kw: [(None, None, None, None, ("1.1.1.1", 443))])
    monkeypatch.setattr(transfer.socket, "create_connection", connect)
    monkeypatch.setattr(transfer.ssl, "create_default_context", Context)
    receipt = transfer.fetch(ia, review, tmp_path, max_bytes=512)
    assert Path(receipt["path"]).read_bytes() == b"book"


@pytest.mark.parametrize(("reply", "delay"), [
    (Reply(status=429, **{"Retry-After": "120"}), 120),
    (Reply(status=503, **{"Retry-After": "Thu, 01 Jan 1970 00:02:00 GMT"}), 20),
    (Reply(status=502, **{"Retry-After": "invalid"}), None),
    (Reply(status=408), None),
    (Reply(b"truncated", **{"Content-Length": "25"}), None),
])
def test_transient_response_does_not_publish(monkeypatch, ia, review, tmp_path, reply, delay):
    monkeypatch.setattr("civenthra.discovery.time", lambda: 100)
    with pytest.raises(transfer.TransientError) as exc:
        transfer.fetch(ia, review, tmp_path, max_bytes=512, opener=Client(reply))
    assert exc.value.retry_after == delay
    assert not any(p.is_file() for p in tmp_path.rglob("*"))


@pytest.fixture
def moved(tmp_path, ia, review):
    old = tmp_path / "old"
    new = tmp_path / "moved"
    receipt = transfer.fetch(ia, review, old / "quarantine", max_bytes=512, opener=Client(Reply()))
    row = dict(source="ia", uid=ia["uid"], path=receipt["path"], sha256=receipt["sha256"],
               record=json.dumps(ia), review=json.dumps(review))
    old.rename(new)
    target = new / Path(row["path"]).relative_to(old.resolve())
    return new, row, target, target.with_name("book.txt.receipt.json")


def test_moved_workspace_is_verified_and_resumed_without_rewriting(moved, ia, review):
    workspace, row, target, sidecar = moved
    original = sidecar.read_bytes()
    assert transfer.verified_path(row, workspace) == target
    receipt = transfer.fetch(ia, review, workspace / "quarantine", max_bytes=512, opener=Client())
    assert receipt["path"] == str(target)
    assert receipt["resume_status"] == "already_verified"
    assert sidecar.read_bytes() == original
    target.unlink()
    with pytest.raises(CollectionError):
        transfer.verified_path(row, workspace)


@pytest.mark.parametrize("key,value", [
    ("path", "/wrong/book.txt"), ("uid", "other"), ("source_id", "other"),
    ("item_id", "wrong"), ("allowed_hosts", ["unapproved.example"]),
    ("rights", {}), ("bytes", 1), ("final_url", "https://elsewhere.example/book.txt"),
    ("sha256", "0" * 64),
])
def test_moved_receipt_still_must_match(moved, key, value):
    workspace, row, _, sidecar = moved
    receipt = json.loads(sidecar.read_text(encoding="utf-8"))
    receipt[key] = value
    sidecar.write_text(json.dumps(receipt), encoding="utf-8")
    with pytest.raises(CollectionError):
        transfer.verified_path(row, workspace)


def test_moved_catalog_must_match(moved):
    workspace, row, target, _ = moved
    for key, value in (("path", str(target.with_name("other.txt"))),
                       ("uid", "other"), ("sha256", "0" * 64)):
        with pytest.raises(CollectionError):
            transfer.verified_path(dict(row, **{key: value}), workspace)
    target.write_bytes(b"changed")
    with pytest.raises(CollectionError):
        transfer.verified_path(row, workspace)


def test_linked_quarantine_is_rejected(moved):
    workspace, row, _, _ = moved
    root = workspace / "quarantine"
    outside = workspace.parent / "external"
    root.rename(outside)
    try:
        root.symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("directory symlinks unavailable")
    with pytest.raises(CollectionError, match="link"):
        transfer.verified_path(row, workspace)
