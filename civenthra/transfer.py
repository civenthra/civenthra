"""Transfer an individually reviewed edition into a local quarantine."""
from __future__ import annotations

import hashlib
import http.client
import ipaddress
import json
import re
import socket
import ssl
import tempfile
from contextlib import contextmanager
from pathlib import Path, PurePosixPath, PureWindowsPath
from urllib.parse import parse_qsl, unquote, urljoin, urlsplit

from .collect import (CollectionError, _request, _resume_receipt,
                      _write_json_atomic, download_url)
from .discovery import TransientError, retry_after
from .sources import ENCRYPTED_HINTS, validate_collection_manifest

_IA_SERVER = re.compile(r"(?:ia|dn)[0-9]{5,8}\.[a-z]{2}\.archive\.org")
_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
_PRIVATE = re.compile(r"auth|pass|secret|token|credential|signature|session|cookie|key|^sig$|^jwt$", re.I)


def _public_host(host: str) -> None:
    labels = host.split(".")
    if (len(host) > 253 or len(labels) < 2 or not labels[-1].isalpha()
            or labels[-1] in {"local", "internal", "localhost", "lan", "home", "onion"}
            or not all(_LABEL.fullmatch(label) for label in labels)):
        raise CollectionError("expected a public DNS hostname")


def _check_url(url: str):
    if (not isinstance(url, str) or not url.isascii()
            or re.search(r"[\x00-\x20\x7f\\]", url)):
        raise CollectionError("unsafe URL characters")
    try:
        parsed = urlsplit(url)
        if (parsed.scheme != "https" or not parsed.hostname or "@" in parsed.netloc
                or parsed.port not in (None, 443) or parsed.fragment):
            raise CollectionError("expected credential-free HTTPS on port 443")
    except ValueError as exc:
        raise CollectionError("invalid HTTPS URL") from exc
    _public_host(parsed.hostname)
    if any(_PRIVATE.search(k) for k, _ in parse_qsl(parsed.query, keep_blank_values=True)):
        raise CollectionError("credential-like URL parameters are refused")
    return parsed


def _item(record, review):
    try:
        source, uid = record["source"], record["uid"]
        if source not in ("ia", "openalex") or not isinstance(uid, str) or not uid.strip():
            raise CollectionError("invalid source or identifier")
        hosts = review.get("allowed_hosts", [])
        if not isinstance(hosts, list) or not all(isinstance(h, str) for h in hosts):
            raise CollectionError("expected a reviewed host list")
        for host in hosts:
            _public_host(host)
        url = record["download_url"]
        parsed = _check_url(url)
        if source == "ia":
            path = unquote(parsed.path)
            if (set(hosts) - {"archive.org"} or parsed.hostname != "archive.org"
                    or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", uid)
                    or not re.fullmatch(r"/download/" + re.escape(uid) + r"/[^/\\\x00-\x1f\x7f]+\.(?i:txt)", path)):
                raise CollectionError("expected an Internet Archive text for this identifier")
            hosts = ["archive.org"]
        item = {
            "source_id": source,
            "item_id": hashlib.sha256(f"{source}:{uid}".encode()).hexdigest(),
            "title": record["title"], "download_url": url,
            "filename": "book.txt" if source == "ia" else "book.pdf",
            "rights": review["rights"], "access": review["access"],
        }
        _check_url(item["rights"]["evidence_url"])
        validate_collection_manifest(
            {"schema": 1, "territory": review["territory"], "items": [item]},
            {"sources": [{"id": source, "allowed_hosts": hosts}]},
        )
        return item, list(hosts)
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise CollectionError("invalid item, approved hosts or rights review") from exc


def validate(record: dict, review: dict) -> None:
    """Validate a review offline before queuing any transfer."""
    _item(record, review)


@contextmanager
def _public_response(request, timeout):
    # Connect to a checked numeric address, retaining the reviewed TLS hostname.
    # A second lookup between validation and connect could otherwise change it.
    host = request.origin_req_host
    addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    ips = [ipaddress.ip_address(a[4][0]) for a in addresses]
    if not ips or any(not ip.is_global or ip.is_multicast for ip in ips):
        raise CollectionError("host does not resolve exclusively to public addresses")
    context = ssl.create_default_context()
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    connection = http.client.HTTPSConnection(host, timeout=timeout, context=context)
    try:
        for _, _, _, _, addr in addresses:
            try:
                sock = socket.create_connection((addr[0], 443), timeout)
                break
            except OSError as exc:
                last_error = exc
        else:
            raise TransientError("cannot reach reviewed host") from last_error
        with sock:
            connection.sock = context.wrap_socket(sock, server_hostname=host)
            connection.request("GET", request.selector, headers=dict(request.header_items()))
            with connection.getresponse() as response:
                response.url = request.full_url
                yield response
    finally:
        connection.close()


class _CheckedOpener:
    """Check each hop before connecting and capture length for the streaming downloader."""

    def __init__(self, hosts, source, opener):
        self.hosts = hosts
        self.source = source
        self.request = opener.open if opener is not None else _public_response
        self.length = None

    def check(self, url):
        parsed = _check_url(url)
        if parsed.hostname not in self.hosts:
            if self.source != "ia" or not _IA_SERVER.fullmatch(parsed.hostname):
                raise CollectionError("unapproved transfer host")
            self.hosts.append(parsed.hostname)
        if any(h in unquote(parsed.path).lower() for h in ENCRYPTED_HINTS):
            raise CollectionError("encrypted file refused")

    @contextmanager
    def open(self, request, timeout):
        url = request.full_url
        for _ in range(6):
            self.check(url)
            with self.request(_request(url), timeout=timeout) as response:
                self.check(response.geturl())
                status = getattr(response, "status", 200)
                if status in (301, 302, 303, 307, 308) and response.headers.get("Location"):
                    url = urljoin(url, response.headers["Location"])
                    continue
                if status in (408, 429) or 500 <= status < 600:
                    raise TransientError(f"transfer HTTP {status}",
                                         retry_after(response.headers.get("Retry-After")))
                if status != 200 or response.headers.get("Content-Range"):
                    raise CollectionError(f"expected a complete HTTP 200 response, got {status}")
                length = response.headers.get("Content-Length")
                if length is not None:
                    if not re.fullmatch(r"[0-9]{1,18}", length):
                        raise CollectionError("invalid Content-Length")
                    self.length = int(length)
                yield response
                return
        raise CollectionError("too many redirects")


def _check_file(path, receipt, length):
    size = path.stat().st_size
    if length is not None and size < length:
        raise TransientError("incomplete response")
    if not size or size != receipt["bytes"] or (length is not None and length != size):
        raise CollectionError("empty or incomplete response")
    with path.open("rb") as stream:
        head = stream.read(4096)
        if path.suffix == ".pdf":
            stream.seek(max(0, size - 4096))
            if not head.startswith(b"%PDF-") or b"%%EOF" not in stream.read():
                raise CollectionError("missing PDF header or end marker")
        else:
            if (b"\x00" in head or head.startswith(b"%PDF-")
                    or "html" in receipt["content_type"].lower()
                    or re.search(rb"<(?:!doctype|html|body|head|script|form)\b", head, re.I)):
                raise CollectionError("expected plain text, received HTML or binary data")
            with path.open(encoding="utf-8-sig") as text:
                nonempty = False
                while chunk := text.read(65536):
                    if "\x00" in chunk:
                        raise CollectionError("binary data in text file")
                    nonempty = nonempty or bool(chunk.strip())
                if not nonempty:
                    raise CollectionError("empty text file")


def _target(root, item):
    root = Path(root)
    root = root.parent.resolve() / root.name
    key = item["item_id"]
    target = root / item["source_id"] / key[:2] / key / item["filename"]
    sidecar = target.with_name(target.name + ".receipt.json")
    if any(p.is_symlink() or p.resolve() != p for p in (root, target, sidecar)):
        raise CollectionError("quarantine path contains a link")
    return target, sidecar


def _matches_location(stored, target):
    # Old prefixes are provenance only. Never read a file through a stored path.
    if stored == str(target):
        return True
    if not isinstance(stored, str) or target.parents[3].name != "quarantine":
        return False
    path = PurePosixPath(stored.replace("\\", "/"))
    return ((path.is_absolute() or PureWindowsPath(stored).is_absolute())
            and ".." not in path.parts and path.parts[-5:] == target.parts[-5:])


def _evidence(item, record, review, hosts):
    return {
        "uid": record["uid"], "title": item["title"], "territory": review["territory"],
        "rights": item["rights"], "access": item["access"], "allowed_hosts": hosts,
        "quarantine_status": "awaiting_human_import_approval",
    }


def _existing(target, sidecar, item, evidence, client, max_bytes=None):
    receipt = _resume_receipt(target, sidecar, item)
    if receipt is None:
        return None
    if (any(receipt.get(k) != v for k, v in evidence.items())
            or type(receipt.get("bytes")) is not int
            or (max_bytes is not None and receipt["bytes"] > max_bytes)
            or not _matches_location(receipt.get("path"), target)):
        raise CollectionError("prior receipt does not match review, path or byte limit")
    client.check(receipt["final_url"])
    _check_file(target, receipt, None)
    return dict(receipt, path=str(target))


def verified_path(row, workspace: Path) -> Path:
    """Locate and verify a workspace item offline, including a moved v0.3.0 pair."""
    try:
        record, review = json.loads(row["record"]), json.loads(row["review"])
        item, hosts = _item(record, review)
        target, sidecar = _target(Path(workspace).resolve() / "quarantine", item)
        if (row["source"] != record["source"] or row["uid"] != record["uid"]
                or not _matches_location(row["path"], target)):
            raise CollectionError("catalog identity or path mismatch")
        client = _CheckedOpener(hosts.copy(), item["source_id"], None)
        receipt = _existing(target, sidecar, item, _evidence(item, record, review, hosts), client)
        if receipt is None or receipt["sha256"] != row["sha256"]:
            raise CollectionError("missing file or catalog hash mismatch")
        return target
    except CollectionError:
        raise
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError) as exc:
        raise CollectionError("file or receipt verification failed") from exc


def fetch(record: dict, review: dict, root: Path, *, max_bytes: int, opener=None) -> dict:
    """Publish a verified file and its receipt together, never overwriting a prior pair."""
    item, hosts = _item(record, review)
    if type(max_bytes) is not int or max_bytes <= 0:
        raise CollectionError("positive byte limit required")
    source = item["source_id"]
    evidence = _evidence(item, record, review, hosts)
    try:
        target, sidecar = _target(root, item)
        folder = target.parent
        client = _CheckedOpener(hosts.copy(), source, opener)
        existing = _existing(target, sidecar, item, evidence, client, max_bytes)
        if existing is not None:
            return existing
        if folder.exists():
            raise CollectionError("quarantine folder already exists without evidence")
        folder.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
            stage = Path(tmp) / "item"
            receipt = download_url(item["download_url"], stage / target.name,
                                   allowed_hosts=client.hosts, max_bytes=max_bytes, opener=client)
            _check_file(stage / target.name, receipt, client.length)
            receipt.update(evidence, schema=1, source_id=source, item_id=item["item_id"], path=str(target))
            _write_json_atomic(stage / sidecar.name, receipt)
            stage.rename(folder)
            return receipt
    except CollectionError as exc:
        if isinstance(exc.__cause__, (TimeoutError, ConnectionError, socket.gaierror)):
            raise TransientError("transfer network failure") from exc
        raise
    except (http.client.IncompleteRead, http.client.RemoteDisconnected) as exc:
        raise TransientError("transfer interrupted") from exc
    except (OSError, ValueError, KeyError, TypeError, AttributeError, http.client.HTTPException) as exc:
        raise CollectionError("transfer or evidence verification failed") from exc
