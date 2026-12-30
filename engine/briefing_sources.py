"""Bounded public lookups for the desktop HUD. No chat, model or device access."""

from __future__ import annotations

import base64
import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from io import BytesIO
from time import monotonic
from urllib.parse import quote, unquote, urlencode, urlsplit
from xml.etree import ElementTree

import requests
from PIL import Image

_WIKI = "https://en.wikipedia.org"
_NEWS = "https://news.google.com"
_AGENT = "JarvisDesktop/1.0 (https://github.com/AbhiDevLab/J.A.R.V.I.S)"


def _valid(url, host, prefix):
    try:
        parsed = urlsplit(url)
        path = unquote(parsed.path)
        return (
            len(url) <= 3000
            and parsed.scheme == "https"
            and parsed.netloc == host
            and path.startswith(prefix)
            and ".." not in path
            and "\\" not in path
            and not any(ord(c) < 32 for c in url)
        )
    except (ValueError, TypeError, AttributeError):
        return False


def _image_url(url):
    return any(
        _valid(url, host, "/wikipedia/") for host in ("upload.wikimedia.org", "thumb.wikimedia.org")
    )


def _get(url, limit, stop):
    if stop.is_set() or not (
        _image_url(url)
        or _valid(url, "en.wikipedia.org", "/w/api.php")
        or _valid(url, "news.google.com", "/rss/search")
    ):
        raise ValueError("Request cancelled or unsupported source")
    deadline = monotonic() + 16
    with requests.get(
        url, headers={"User-Agent": _AGENT}, timeout=(7, 9), allow_redirects=False, stream=True
    ) as response:
        if response.status_code != 200 or int(response.headers.get("Content-Length", 0)) > limit:
            raise ValueError("Source unavailable")
        content = bytearray()
        for part in response.iter_content(16384):
            if stop.is_set() or monotonic() > deadline or len(content) + len(part) > limit:
                raise ValueError("Source limit reached")
            content.extend(part)
        return bytes(content)


def _text(value, limit):
    return " ".join(value.split())[:limit] if isinstance(value, str) else ""


def _article(title):
    return _WIKI + "/wiki/" + quote(title.replace(" ", "_"), safe="")


def pages(topic, stop):
    params = {
        "action": "query",
        "format": "json",
        "formatversion": 2,
        "generator": "search",
        "gsrsearch": topic,
        "gsrlimit": 7,
        "gsrnamespace": 0,
        "prop": "extracts|pageimages|description",
        "exintro": 1,
        "explaintext": 1,
        "exlimit": 7,
        "exchars": 2600,
        "piprop": "thumbnail|name",
        "pithumbsize": 500,
        "pilicense": "any",
        "pilimit": 7,
    }
    raw = _get(_WIKI + "/w/api.php?" + urlencode(params, quote_via=quote), 250000, stop)
    data = json.loads(raw).get("query", {}).get("pages", [])
    results, seen = [], set()
    for row in sorted(data, key=lambda p: p.get("index", 100)):
        title = _text(row.get("title"), 140)
        if not title or "(disambiguation)" in title or row.get("ns", 0) != 0:
            continue
        page = {
            "title": title,
            "description": _text(row.get("description"), 160),
            "url": _article(title),
            "extract": _text(row.get("extract"), 2600),
        }
        thumb = row.get("thumbnail", {})
        url = thumb.get("source", "")
        if (
            _image_url(url)
            and url not in seen
            and len(seen) < 5
            and 0 < thumb.get("width", 0) <= 1500
            and 0 < thumb.get("height", 0) <= 1800
        ):
            page.update(slot=len(seen), thumb=url)
            if row.get("pageimage"):
                page["credit"] = _article("File:" + row["pageimage"])
            seen.add(url)
        results.append(page)
    return results


def preview(url, stop):
    """Decode only small raster thumbnails and return inert, re-encoded JPEG data."""
    if not _image_url(url):
        raise ValueError("Not a preview")
    data = _get(url, 560000, stop)
    try:
        image = Image.open(BytesIO(data), formats=("JPEG", "PNG", "WEBP"))
    except Image.DecompressionBombError as error:
        raise ValueError("Preview dimensions exceed limits") from error
    with image:
        if image.width > 1600 or image.height > 2000 or stop.is_set():
            raise ValueError("Image too large")
        image.thumbnail((720, 860))
        output = BytesIO()
        image.convert("RGB").save(output, "JPEG", quality=87)
        return "data:image/jpeg;base64," + base64.b64encode(output.getvalue()).decode("ascii")


def parse_reports(raw, topic, now):
    # Decode as UTF-8 before inspecting declarations. External XML is never required.
    text = raw.decode("utf-8")
    if "<!DOCTYPE" in text or "<!ENTITY" in text or "\x00" in text:
        raise ValueError("Unsupported feed")
    reports = {}
    for item in ElementTree.fromstring(text).iter("item"):
        url = item.findtext("link", "").strip()
        if not any(_valid(url, "news.google.com", part) for part in ("/rss/articles/", "/articles/")):
            continue
        try:
            date = parsedate_to_datetime(item.findtext("pubDate", ""))
            if not timedelta(0) <= now - date <= timedelta(days=30):
                continue
        except (TypeError, ValueError, OverflowError):
            continue
        source = _text(item.findtext("source"), 90)
        title = _text(item.findtext("title"), 300).removesuffix(" - " + source)
        if not title or not source:
            continue
        if topic.endswith(" economy"):
            place = re.escape(topic[:-8].casefold())
            t = title.casefold()
            if not re.search(rf"\b{place}\b", t) or not re.search(
                r"gdp|econom|industrial output|retail|sales", t
            ):
                continue
            if not re.search(rf"{place}(?:['’]s)? (?:econom|gdp)|economy of {place}\b|\d", t):
                continue
        reports[title.casefold()] = {
            "title": title,
            "source": source,
            "url": url,
            "date": date.date().isoformat(),
        }
    return sorted(reports.values(), key=lambda report: report["date"], reverse=True)[:3]


def headlines(topic, stop):
    query = topic
    if topic.endswith(" economy"):
        place = topic[:-8].replace('"', "")
        query = f'intitle:"{place}" intitle:economy OR intitle:GDP'
    params = {"q": query + " when:30d", "hl": "en-US", "gl": "US", "ceid": "US:en"}
    body = _get(_NEWS + "/rss/search?" + urlencode(params, quote_via=quote), 900000, stop)
    return parse_reports(body, topic, datetime.now(timezone.utc))


def lookup(topic, current, stop):
    """Keep usable context when one provider is offline. Do not silently invent a fresh update."""
    results = {"pages": [], "news": []}
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = {pool.submit(pages, topic, stop): "pages"}
        if current:
            jobs[pool.submit(headlines, topic, stop)] = "news"
        for job in as_completed(jobs):
            try:
                results[jobs[job]] = job.result()
            except (OSError, ValueError, TypeError, KeyError, AttributeError, ElementTree.ParseError):
                continue
    return results
