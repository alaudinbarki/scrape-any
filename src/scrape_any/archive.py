"""Web archives: read any page as it was on a past date, list every snapshot, recover a whole old site.

Wayback Machine (web.archive.org), fully supported:
  * ``snapshot_url(url, when)`` gives the raw archived page closest to ``when`` (``id_`` mode = the
    original HTML without the Wayback toolbar and without rewritten links, so extraction and crawling
    behave exactly as on the live site, and relative links resolve to the original URLs).
  * ``snapshots(...)`` lists captures of one URL from the CDX API (deduped by content digest).
  * ``site_urls(...)`` lists every URL the archive holds for a domain (how you recover a deleted site).

archive.today (archive.ph), best effort: it has no public API and often shows a captcha, so it is
opened with the stealth browser through its ``/newest/`` and ``/oldest/`` redirects.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from urllib.parse import quote, urlparse

WAYBACK = "https://web.archive.org"
CDX = WAYBACK + "/cdx/search/cdx"
ARCHIVE_TODAY = "https://archive.ph"
TS_RE = re.compile(r"/web/(\d{4,14})(?:[a-z_]{0,3}_)?/")
CDX_FIELDS = ["timestamp", "original", "statuscode", "mimetype", "digest", "length"]


def normalize_when(when: str | None) -> str:
    """'latest' / 'earliest' / '2019' / '2019-05-01' / '20190501123000' -> a Wayback timestamp."""
    w = (when or "latest").strip().lower()
    if w in ("latest", "newest", "now", "last"):
        return datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    if w in ("earliest", "oldest", "first"):
        return "1"
    digits = re.sub(r"[^0-9]", "", w)
    if not 4 <= len(digits) <= 14:
        raise ValueError(
            f"bad archive date {when!r}: use latest, earliest, YYYY, YYYY-MM-DD or YYYYMMDDhhmmss"
        )
    # Wayback reads a partial date as its end ("2015" -> Dec 2015, often landing in 2016). Aim for the
    # middle of the period instead, so the closest capture falls inside the year or month asked for.
    if len(digits) == 4:
        digits += "0701"
    elif len(digits) == 6:
        digits += "15"
    return digits


def snapshot_url(url: str, when: str | None = "latest") -> str:
    """Raw archived copy of ``url`` closest to ``when``. Wayback redirects to the nearest capture."""
    return f"{WAYBACK}/web/{normalize_when(when)}id_/{url}"


def archive_today_url(url: str, when: str | None = "latest") -> str:
    which = "oldest" if (when or "").lower() in ("earliest", "oldest", "first") else "newest"
    return f"{ARCHIVE_TODAY}/{which}/{url}"


def is_archive_url(url: str) -> bool:
    host = urlparse(url).netloc.lower()
    return host.endswith("web.archive.org") or host.split(":")[0] in (
        "archive.ph",
        "archive.today",
        "archive.is",
        "archive.li",
        "archive.vn",
        "archive.md",
    )


def snapshot_time(archive_url: str) -> str | None:
    """ISO time of the capture from a Wayback URL, e.g. '2015-01-02T00:01:31Z'."""
    m = TS_RE.search(archive_url or "")
    if not m:
        return None
    ts = m.group(1).ljust(14, "0")
    try:
        return (
            datetime.strptime(ts, "%Y%m%d%H%M%S")
            .replace(tzinfo=timezone.utc)
            .isoformat()
            .replace("+00:00", "Z")
        )
    except ValueError:
        return None


def _rows(body: str) -> list[list[str]]:
    body = (body or "").strip()
    if not body:
        return []
    data = json.loads(body)
    return data[1:] if data and data[0] == CDX_FIELDS else data


def _cdx_url(params: dict) -> str:
    parts = [f"{k}={quote(str(v), safe='*:/')}" for k, v in params.items() if v not in (None, "", False)]
    return CDX + "?" + "&".join(parts)


def _text(resp) -> str:
    body = getattr(resp, "body", b"")
    return body.decode("utf-8", "replace") if isinstance(body, bytes) else str(body)


def snapshots(
    get,
    url: str,
    *,
    date_from: str | None = None,
    date_to: str | None = None,
    limit: int = 1000,
    only_ok: bool = True,
    unique_content: bool = True,
) -> list[dict]:
    """Every capture of ``url`` (oldest first). ``unique_content`` drops captures whose page did not change."""
    params = {
        "url": url,
        "output": "json",
        "fl": ",".join(CDX_FIELDS),
        "limit": limit,
        "from": re.sub(r"[^0-9]", "", date_from or ""),
        "to": re.sub(r"[^0-9]", "", date_to or ""),
        "collapse": "digest" if unique_content else None,
        "filter": "statuscode:200" if only_ok else None,
    }
    resp = get(_cdx_url(params))
    if getattr(resp, "status", 0) != 200:
        raise RuntimeError(f"Wayback CDX answered HTTP {getattr(resp, 'status', '?')}")
    out = []
    for ts, original, status, mime, digest, length in _rows(_text(resp)):
        out.append(
            {
                "url": original,
                "snapshot_time": snapshot_time(f"/web/{ts}/"),
                "timestamp": ts,
                "status": status,
                "mimetype": mime,
                "digest": digest,
                "length": length,
                "snapshot_url": f"{WAYBACK}/web/{ts}/{original}",
                "raw_url": f"{WAYBACK}/web/{ts}id_/{original}",
            }
        )
    return out


def site_urls(
    get,
    domain: str,
    *,
    date_from: str | None = None,
    date_to: str | None = None,
    limit: int = 10000,
    html_only: bool = True,
    subdomains: bool = True,
) -> list[dict]:
    """Every distinct URL the Wayback Machine holds for a domain (first capture of each)."""
    host = urlparse(domain if "//" in domain else "http://" + domain).netloc or domain
    params = {
        "url": host.removeprefix("www."),
        "matchType": "domain" if subdomains else "host",
        "output": "json",
        "fl": ",".join(CDX_FIELDS),
        "collapse": "urlkey",
        "limit": limit,
        "from": re.sub(r"[^0-9]", "", date_from or ""),
        "to": re.sub(r"[^0-9]", "", date_to or ""),
        "filter": "mimetype:text/html" if html_only else None,
    }
    resp = get(_cdx_url(params))
    if getattr(resp, "status", 0) != 200:
        raise RuntimeError(f"Wayback CDX answered HTTP {getattr(resp, 'status', '?')}")
    out = []
    for ts, original, status, mime, _digest, length in _rows(_text(resp)):
        out.append(
            {
                "url": original,
                "first_seen": snapshot_time(f"/web/{ts}/"),
                "status": status,
                "mimetype": mime,
                "length": length,
                "raw_url": f"{WAYBACK}/web/{ts}id_/{original}",
            }
        )
    return out
