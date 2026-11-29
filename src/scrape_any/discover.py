"""robots.txt rules and sitemap discovery (sitemap indexes and .gz sitemaps included)."""

from __future__ import annotations

import gzip
import re
import urllib.robotparser
from urllib.parse import urlparse

LOC_RE = re.compile(r"<loc>\s*(?:<!\[CDATA\[)?\s*([^<\]\s]+)\s*(?:\]\]>)?\s*</loc>", re.I)


def site_root(url: str) -> str:
    p = urlparse(url)
    return f"{p.scheme}://{p.netloc}"


def _body_text(resp) -> str:
    body = getattr(resp, "body", b"")
    if isinstance(body, bytes):
        if body[:2] == b"\x1f\x8b":
            try:
                body = gzip.decompress(body)
            except OSError:
                return ""
        return body.decode("utf-8", "ignore")
    return str(body)


class Robots:
    """Caches robots.txt per host. Missing or unreadable robots.txt means everything is allowed."""

    def __init__(self, get, user_agent: str = "*"):
        self._get = get
        self.ua = user_agent
        self._cache: dict[str, tuple[urllib.robotparser.RobotFileParser, list[str]]] = {}

    def _load(self, url: str):
        root = site_root(url)
        if root not in self._cache:
            rp = urllib.robotparser.RobotFileParser()
            lines: list[str] = []
            try:
                r = self._get(root + "/robots.txt")
                if r is not None and getattr(r, "status", 0) == 200:
                    lines = _body_text(r).splitlines()
            except Exception:
                lines = []
            rp.parse(lines)
            sitemaps = [ln.split(":", 1)[1].strip() for ln in lines if ln.lower().startswith("sitemap:")]
            self._cache[root] = (rp, sitemaps)
        return self._cache[root]

    def allowed(self, url: str) -> bool:
        return self._load(url)[0].can_fetch(self.ua, url)

    def crawl_delay(self, url: str) -> float | None:
        d = self._load(url)[0].crawl_delay(self.ua)
        return float(d) if d else None

    def sitemaps(self, url: str) -> list[str]:
        return list(self._load(url)[1])


def parse_sitemap(xml: str) -> tuple[list[str], list[str]]:
    """Return (page_urls, child_sitemap_urls) from one sitemap or sitemap index document."""
    locs = [m.replace("&amp;", "&") for m in LOC_RE.findall(xml)]
    if "<sitemapindex" in xml.lower():
        return [], locs
    return locs, []


def sitemap_urls(
    get, start_url: str, robots: Robots | None = None, limit: int = 50000, max_sitemaps: int = 200
) -> list[str]:
    """Every page URL found in the site's sitemaps, following indexes. Same host only."""
    host = urlparse(start_url).netloc
    root = site_root(start_url)
    queue = (robots.sitemaps(start_url) if robots else []) or [
        root + "/sitemap.xml",
        root + "/sitemap_index.xml",
    ]
    seen_maps, pages, seen_pages = set(), [], set()
    while queue and len(seen_maps) < max_sitemaps and len(pages) < limit:
        sm = queue.pop(0)
        if sm in seen_maps:
            continue
        seen_maps.add(sm)
        try:
            r = get(sm)
        except Exception:
            continue
        if r is None or getattr(r, "status", 0) != 200:
            continue
        found, children = parse_sitemap(_body_text(r))
        queue.extend(c for c in children if c not in seen_maps)
        for u in found:
            if urlparse(u).netloc == host and u not in seen_pages:
                seen_pages.add(u)
                pages.append(u)
                if len(pages) >= limit:
                    break
    return pages
