"""Bounded metadata lookups. A candidate or license hint never authorizes a download."""
from __future__ import annotations

import http.client
import json
import math
import os
import re
import urllib.error
from email.utils import parsedate_to_datetime
from time import time
from urllib.parse import quote, urlencode, urlsplit

from .collect import CollectionError, DEFAULT_TIMEOUT, _opener, _read_response, _request

IA = "https://archive.org"
OPENALEX = "https://api.openalex.org/works"
COLLECTIONS = ("cdl", "toronto", "universallibrary", "wellcomelibrary",
               "library_of_congress", "harvard", "cornell", "princeton",
               "smithsonian", "getty")
IA_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")
BLOCKED = {"inlibrary", "printdisabled", "borrow_only", "lendinglibrary"}
FLAGS = ("is_dark", "dark", "private", "restricted", "access-restricted-item",
         "access-restricted", "borrow_only", "borrow-only", "drm", "encrypted")


class TransientError(CollectionError):
    """Caller may retry after the requested delay, subject to its own budget."""

    def __init__(self, message, retry_after=None):
        super().__init__(message)
        self.retry_after = retry_after


def retry_after(value: str) -> int | None:
    if not value:
        return None
    if re.fullmatch(r"[0-9]{1,9}", value):
        return int(value)
    try:
        retry = parsedate_to_datetime(value)
        if retry.tzinfo:
            return max(0, math.ceil(retry.timestamp() - time()))
    except (TypeError, ValueError, OverflowError, OSError):
        pass
    return None


def _json(url: str) -> dict:
    request = _request(url)
    if url.startswith(OPENALEX + "?"):
        key = os.environ.get("OPENALEX_API_KEY", "").strip()
        if key:
            if not re.fullmatch(r"[!-~]+", key):
                raise CollectionError("invalid OpenAlex key format")
            request.add_unredirected_header("Authorization", "Bearer " + key)
    try:
        # An empty redirect allowlist pins each lookup to its initial endpoint.
        with _opener([]).open(request, timeout=DEFAULT_TIMEOUT) as response:
            if response.geturl() != url:
                raise CollectionError("metadata redirect refused")
            data = json.loads(_read_response(response, 16 * 1024 * 1024))
    except urllib.error.HTTPError as exc:
        delay = (exc.headers or {}).get("Retry-After", "")
        exc.close()
        message = f"metadata HTTP {exc.code}"
        if exc.code in (408, 429) or 500 <= exc.code < 600:
            seconds = retry_after(delay)
            raise TransientError(message, seconds) from None
        if exc.code == 401 and url.startswith(OPENALEX + "?"):
            message += " (check OPENALEX_API_KEY for cursor paging)"
        raise CollectionError(message) from None
    except (OSError, http.client.HTTPException):
        raise TransientError("metadata network failure") from None
    except (ValueError, RecursionError):
        raise CollectionError("invalid metadata response") from None
    if not isinstance(data, dict) or "error" in data:
        raise CollectionError("invalid metadata object")
    return data


def _text(value) -> str:
    if isinstance(value, list):
        return "; ".join(_text(v) for v in value if v)
    return str(value).strip() if isinstance(value, (str, int)) else ""


def _doi(value) -> str:
    return re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", _text(value).lower())


def _blocked(record: dict) -> bool:
    collections = record.get("collection", [])
    if isinstance(collections, str):
        collections = [collections]
    return (not isinstance(collections, list)
            or any(_text(c).lower() in BLOCKED for c in collections)
            or any(str(record.get(k, False)).lower() not in ("false", "0") for k in FLAGS))


def _ia_record(row: dict) -> dict | None:
    uid = _text(row.get("identifier"))
    title = _text(row.get("title"))
    if not IA_ID.fullmatch(uid) or not title or _blocked(row):
        return None
    return dict(uid=uid, title=title, author=_text(row.get("creator")),
                year=_text(row.get("year")) or _text(row.get("date"))[:4],
                doi=_doi(row.get("doi")), landing_url=f"{IA}/details/{uid}",
                license=_text(row.get("licenseurl")), download_url="")


def resolve_ia(uid: str) -> dict:
    """Use the file list of the exact item. Never guess a derived filename."""
    if not isinstance(uid, str) or not IA_ID.fullmatch(uid):
        raise CollectionError("invalid IA identifier")
    data = _json(f"{IA}/metadata/{uid}")
    meta, files = data.get("metadata"), data.get("files")
    if (not isinstance(meta, dict) or meta.get("identifier") != uid
            or meta.get("mediatype") != "texts" or not isinstance(files, list)
            or _blocked(data) or _blocked(meta)):
        raise CollectionError("IA item unavailable, restricted or mismatched")
    for file in files:
        if not isinstance(file, dict) or file.get("format") != "DjVuTXT" or _blocked(file):
            continue
        name = file.get("name")
        if (not isinstance(name, str) or not name.endswith(".txt")
                or re.search(r"[/\\\x00-\x1f\x7f]|encrypted|_drm|\.lcp", name, re.I)
                or str(file.get("size")) == "0"):
            continue
        return dict(download_url=f"{IA}/download/{uid}/{quote(name, safe='')}",
                    license=_text(meta.get("licenseurl")))
    raise CollectionError("no public DjVuTXT file")


def _public_url(value) -> str:
    # Discovery does not approve hosts. Never persist signed/session links.
    if not isinstance(value, str) or not value.isascii() or re.search(r"[\s\\\x00-\x1f\x7f]", value):
        return ""
    try:
        parsed = urlsplit(value)
        if (parsed.scheme == "https" and parsed.hostname and parsed.username is None
                and parsed.port in (None, 443) and not parsed.query and not parsed.fragment):
            return value
    except ValueError:
        pass
    return ""


def _oa_record(row: dict) -> dict | None:
    uid = _text(row.get("id")).removeprefix("https://openalex.org/")
    title = _text(row.get("title") or row.get("display_name"))
    oa = row.get("open_access")
    if (not re.fullmatch(r"W\d+", uid) or not title or row.get("type") != "book"
            or not isinstance(oa, dict) or oa.get("is_oa") is not True or _blocked(row)):
        return None
    authors = []
    for entry in row.get("authorships") or []:
        author = entry.get("author") if isinstance(entry, dict) else None
        if isinstance(author, dict) and author.get("display_name"):
            authors.append(_text(author["display_name"]))
    record = dict(uid=uid, title=title, author="; ".join(authors),
                  year=_text(row.get("publication_year")), doi=_doi(row.get("doi")),
                  landing_url=f"https://openalex.org/{uid}", license="", download_url="")
    options = {}
    for location in [row.get("best_oa_location"), *(row.get("locations") or [])]:
        if not isinstance(location, dict) or location.get("is_oa") is not True or _blocked(location):
            continue
        url = _public_url(location.get("pdf_url"))
        if url and url not in options:
            options[url] = dict(download_url=url, license=_text(location.get("license")),
                                landing_url=_public_url(location.get("landing_page_url"))
                                or record["landing_url"])
    if options:
        first, *alternatives = options.values()
        record.update(first)
        if alternatives:
            record["alternatives"] = alternatives
    return record


def _ia_page(query, cursor, size, profile):
    if profile not in ("ten", "all", "opensource") or not re.fullmatch(r"[1-9][0-9]{0,8}", cursor or "1"):
        raise CollectionError("invalid IA profile or page")
    number = int(cursor or "1")
    phrase = query.replace("\\", "\\\\").replace('"', '\\"')
    terms = ["mediatype:texts", f'(subject:"{phrase}" OR title:"{phrase}")',
             'format:"DjVuTXT"', "language:eng", "-collection:inlibrary", "-collection:printdisabled"]
    if profile == "ten":
        terms.append("(" + " OR ".join("collection:" + c for c in COLLECTIONS) + ")")
    elif profile == "opensource":
        terms.append("collection:opensource")
    params = {"q": " AND ".join(terms), "output": "json", "page": number, "rows": size,
              "fl[]": "identifier,title,creator,date,year,doi,collection,licenseurl,access-restricted-item",
              "sort[]": "identifier asc"}
    response = _json(IA + "/advancedsearch.php?" + urlencode(params)).get("response")
    if (not isinstance(response, dict) or type(response.get("numFound")) is not int
            or response["numFound"] < 0 or response.get("start", (number - 1) * size) != (number - 1) * size):
        raise CollectionError("invalid IA page")
    rows = response.get("docs")
    more = number * size < response["numFound"]
    if more and (not isinstance(rows, list) or len(rows) != size):
        raise CollectionError("incomplete IA page")
    return rows, str(number + 1) if more else None


def _oa_page(query, cursor, size):
    params = {"filter": "type:book,is_oa:true", "search": query, "per_page": size,
              "sort": "cited_by_count:desc", "cursor": cursor or "*",
              "select": "id,title,type,authorships,publication_year,doi,open_access,best_oa_location,locations"}
    data = _json(OPENALEX + "?" + urlencode(params))
    meta = data.get("meta")
    if not isinstance(meta, dict):
        raise CollectionError("invalid OpenAlex page")
    following = meta.get("next_cursor")
    if following is not None and (not isinstance(following, str) or following in (cursor, "*")):
        raise CollectionError("invalid OpenAlex cursor")
    return data.get("results"), following or None


def page(source: str, query: str, cursor: str, size: int, profile: str):
    """Fetch one page; callers persist the cursor alongside source, query, size and profile."""
    if (not isinstance(query, str) or not query.strip() or not isinstance(cursor, str)
            or type(size) is not int or not 1 <= size <= 100):
        raise CollectionError("invalid query or page size")
    if source == "ia":
        rows, following = _ia_page(query, cursor, size, profile)
        convert = _ia_record
    elif source == "openalex":
        rows, following = _oa_page(query, cursor, size)
        convert = _oa_record
    else:
        raise CollectionError("unknown discovery source")
    if not isinstance(rows, list) or len(rows) > size or not all(isinstance(r, dict) for r in rows):
        raise CollectionError("invalid metadata records")
    try:
        records = [record for row in rows if (record := convert(row)) is not None]
    except (TypeError, ValueError, RecursionError):
        raise CollectionError("malformed metadata record") from None
    return records, following
