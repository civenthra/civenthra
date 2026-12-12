"""All metadata fixtures are synthetic. No network requests."""
import io
import json
import urllib.error
from urllib.parse import parse_qs, urlsplit

import pytest

from civenthra import discovery as d
from civenthra.collect import CollectionError


@pytest.fixture
def feed(monkeypatch):
    class Opener:
        def __init__(self):
            self.requests = []
            self.payload = {}

        def open(self, request, timeout):
            self.requests.append(request)
            if isinstance(self.payload, Exception):
                raise self.payload
            stream = io.BytesIO(json.dumps(self.payload).encode())
            stream.headers = {}
            stream.geturl = lambda: request.full_url
            return stream

        def params(self):
            return parse_qs(urlsplit(self.requests[-1].full_url).query)

    opener = Opener()

    def no_redirects(hosts):
        assert hosts == []
        return opener

    monkeypatch.setattr(d, "_opener", no_redirects)
    monkeypatch.delenv("OPENALEX_API_KEY", raising=False)
    return opener


@pytest.mark.parametrize("profile", ["ten", "all", "opensource"])
def test_ia_pages(feed, profile, monkeypatch):
    monkeypatch.setenv("OPENALEX_API_KEY", "synthetic")
    row = {"identifier": "vol.01", "title": "Math", "creator": ["One", "Two"], "year": 1900}
    feed.payload = {"response": {"numFound": 3, "docs": [row, dict(row, collection=["inlibrary"])]}}
    records, cursor = d.page("ia", "math", "", 2, profile)
    assert cursor == "2"
    assert records == [dict(uid="vol.01", title="Math", author="One; Two", year="1900", doi="",
                            landing_url="https://archive.org/details/vol.01", license="", download_url="")]
    assert not feed.requests[-1].has_header("Authorization")
    params = feed.params()
    assert params["page"] == ["1"] and params["rows"] == ["2"]
    assert ("collection:cdl" in params["q"][0]) == (profile == "ten")
    assert ("collection:opensource" in params["q"][0]) == (profile == "opensource")
    feed.payload["response"]["docs"] = [dict(row, identifier="../bad")]
    assert d.page("ia", "math", cursor, 2, profile) == ([], None)
    assert feed.params()["page"] == ["2"]


@pytest.fixture
def item(feed):
    feed.payload = {"metadata": {"identifier": "vol", "mediatype": "texts", "licenseurl": "public"},
                    "files": [{"name": "Volume One.txt", "format": "DjVuTXT"}]}
    return feed.payload


def test_ia_exact_file(feed, item):
    item["files"].insert(0, {"name": "private.txt", "format": "DjVuTXT", "private": "true"})
    assert d.resolve_ia("vol") == {"download_url": "https://archive.org/download/vol/Volume%20One.txt",
                                   "license": "public"}
    assert feed.requests[-1].full_url == "https://archive.org/metadata/vol"


@pytest.mark.parametrize("flags", [{"access-restricted-item": "true"}, {"collection": "printdisabled"},
                                   {"collection": ["inlibrary"]}, {"is_dark": True}, {"borrow_only": True},
                                   {"identifier": "other"}, {"mediatype": "movies"}])
def test_reject_restricted_or_mismatched(item, flags):
    item["metadata"].update(flags)
    with pytest.raises(CollectionError):
        d.resolve_ia("vol")


@pytest.mark.parametrize("flags", [{"private": True}, {"name": "../escape.txt"}, {"format": "PDF"},
                                   {"name": "encrypted.txt"}, {"size": "0"}])
def test_no_guessed_file_fallback(item, flags):
    item["files"][0].update(flags)
    with pytest.raises(CollectionError):
        d.resolve_ia("vol")


def test_invalid_input_never_requested(feed):
    with pytest.raises(CollectionError):
        d.resolve_ia("a/b")
    for args in [("ia", "", "", 1, "all"), ("ia", "test", "0", 2, "all"),
                 ("openalex", "q", "", 101, "all"), ("other", "q", "", 12, "all")]:
        with pytest.raises(CollectionError):
            d.page(*args)
    assert not feed.requests


@pytest.fixture
def work(feed):
    book = {"id": "https://openalex.org/W42", "type": "book", "title": "Algebra",
            "open_access": {"is_oa": True}, "doi": "https://doi.org/10.1234/AbC",
            "authorships": [{"author": {"display_name": "Author"}}], "publication_year": 2000,
            "best_oa_location": {"is_oa": False, "pdf_url": "https://example.org/private.pdf"},
            "locations": [{"is_oa": True, "pdf_url": "https://example.org/open.pdf", "license": "cc-by"}]}
    feed.payload = {"results": [book], "meta": {"next_cursor": "opaque+/="}}
    return book


def test_oa_cursor_location_and_key(feed, work, monkeypatch):
    monkeypatch.setenv("OPENALEX_API_KEY", "synthetic")
    rows, cursor = d.page("openalex", "algebra", "", 10, "ten")
    assert feed.params()["cursor"] == ["*"]
    assert feed.params()["filter"] == ["type:book,is_oa:true"]
    req = feed.requests[-1]
    assert "synthetic" not in req.full_url
    assert req.get_header("Authorization") == "Bearer synthetic"
    assert rows == [dict(uid="W42", title="Algebra", author="Author", year="2000", doi="10.1234/abc",
                         download_url="https://example.org/open.pdf", license="cc-by",
                         landing_url="https://openalex.org/W42")]
    feed.payload = {"results": [dict(work, type="article"), dict(work, open_access={"is_oa": False})],
                    "meta": {"next_cursor": None}}
    assert d.page("openalex", "algebra", cursor, 10, "ten") == ([], None)
    assert feed.params()["cursor"] == ["opaque+/="]


@pytest.mark.parametrize("url", [None, "http://example.org/x", "https://u:p@example.org/x",
                                 "https://example.org/x?signature=abc", "https://example.org:99999/x"])
def test_ignore_invalid_or_private_pdf_location(work, url):
    work["locations"][0]["pdf_url"] = url
    rows, _ = d.page("openalex", "test", "", 10, "ten")
    assert rows[0]["download_url"] == rows[0]["license"] == ""


@pytest.mark.parametrize("status", [429, 503, 401])
def test_metadata_error_redaction(feed, status):
    feed.payload = urllib.error.HTTPError("https://example.org", status, "sensitive",
                                          {"Retry-After": "7"}, None)
    with pytest.raises(CollectionError) as info:
        d.page("openalex", "test", "", 1, "all")
    assert "sensitive" not in str(info.value)
    assert isinstance(info.value, d.TransientError) == (status != 401)
    if status != 401:
        assert info.value.retry_after == 7


def test_incomplete_page_and_stuck_cursor(feed):
    feed.payload = {"response": {"numFound": 100, "docs": []}}
    with pytest.raises(CollectionError):
        d.page("ia", "test", "", 10, "all")
    feed.payload = {"results": [], "meta": {"next_cursor": "unchanged"}}
    with pytest.raises(CollectionError):
        d.page("openalex", "test", "unchanged", 10, "all")


def test_distinct_oa_locations_keep_their_own_licenses(work):
    work["locations"] += [dict(work["locations"][0]),
                          {"is_oa": True, "pdf_url": "https://press.example/other.pdf", "license": "cc0"}]
    record = d._oa_record(work)
    assert record["license"] == "cc-by"
    assert len(record["alternatives"]) == 1
    assert record["alternatives"][0]["license"] == "cc0"
