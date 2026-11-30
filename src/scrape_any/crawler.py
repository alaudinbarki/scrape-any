"""The run loop: queue -> robots check -> fetch -> extract -> collect, with pagination and crawling.

Reliability rules (learned from the most common complaints about big hosted scrapers):
  * A hard ``max_items`` cap that is never exceeded, and de-duplication before anything is written.
  * Every run ends with a report: pages ok/failed and why, rows kept, duplicates dropped, and for
    each field how often it was empty, so a blank column is visible instead of silent.
"""

from __future__ import annotations

import logging
import re
import time
from collections import deque
from collections.abc import Iterator
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlparse

from . import archive, discover, extract, licenses, maps
from .fetcher import Fetcher, FetchOptions, FetchResult
from .state import SeenStore, default_path

log = logging.getLogger("scrape_any")

SKIP_EXT = re.compile(
    r"\.(jpe?g|png|gif|webp|avif|svg|ico|bmp|pdf|zip|rar|7z|gz|tgz|mp4|m4v|webm|mp3|wav|avi|mov|css|js|mjs|json|"
    r"woff2?|ttf|eot|xml|rss|atom|exe|dmg|apk|msi|iso|docx?|xlsx?|pptx?|csv)(\?|$)",
    re.I,
)
CONTACT_HINT = re.compile(r"contact|about|team|impressum|imprint|kontakt|support|company|legal|reach", re.I)


@dataclass
class Job:
    urls: list[str]
    fetch: FetchOptions = field(default_factory=FetchOptions)
    # what to extract
    select: str | None = None
    item: str | None = None
    fields: list[tuple[str, str]] = field(default_factory=list)
    markdown: bool = False
    contacts: bool = False  # one merged contact row per site (home + contact/about pages)
    # where to go
    next_sel: str | None = None
    crawl: bool = False
    sitemap: bool = False
    max_depth: int = 3
    max_pages: int = 20
    include: str | None = None
    exclude: str | None = None
    # limits and politeness
    max_items: int | None = None
    dedupe: str | None = "auto"  # field name, "auto" (url / all fields), or None
    delay: float = 1.0
    respect_robots: bool = True
    # web archives
    wayback: str | None = None  # read archived copies: latest | earliest | YYYY[MMDD[hhmmss]]
    archive_today: bool = False  # read archived copies from archive.today instead of the Wayback Machine
    wayback_list: bool = False  # rows = every snapshot of each URL
    wayback_urls: bool = False  # rows = every archived URL of each domain
    date_from: str | None = None
    date_to: str | None = None
    # Google Maps: urls are search phrases ("dentists in Lahore") or Maps place/search URLs
    maps: bool = False
    maps_max: int = 20  # places per search phrase
    maps_lang: str = "en"
    maps_emails: bool = False  # visit each business website for emails and socials
    # business-licence leads (city open data)
    licenses: list[str] = field(default_factory=list)  # preset keys or Socrata "domain/dataset-id"
    since: str = "7d"
    license_types: list[str] = field(default_factory=list)  # keywords, e.g. restaurant, salon
    date_field: str | None = None  # custom Socrata sources only
    date_format: str = "iso"
    licenses_enrich: bool = False  # look each business up on Google Maps
    # --new-only: output only rows no earlier run of this job delivered
    new_only: bool = False
    state_path: str | None = None  # default: ~/.scrape-any/state/<job>.json

    @property
    def archive_mode(self) -> bool:
        return bool(self.wayback or self.archive_today)

    def validate(self) -> None:
        if self.licenses:
            for name in self.licenses:
                licenses.resolve(name, self.date_field, self.date_format)  # raises on unknown
            licenses.parse_since(self.since)
            return
        if not self.urls:
            raise ValueError("give at least one URL")
        if self.fields and not self.item:
            raise ValueError("--field needs --item")
        if self.item and not self.fields:
            raise ValueError("--item needs at least one --field NAME=SELECTOR")
        for name, sel in self.fields:
            if not name or not sel:
                raise ValueError(f"bad field {name!r}={sel!r}: use name=selector")
        for rx in (self.include, self.exclude):
            if rx:
                re.compile(rx)
        if self.maps:
            self.urls = [u.strip() for u in self.urls if u.strip()]
            return
        self.urls = [u if re.match(r"https?://", u) else "https://" + u for u in self.urls]
        if self.wayback:
            archive.normalize_when(self.wayback)  # raises on a bad date
        if self.archive_mode:
            self.respect_robots = False  # we read the archive, never the live site


@dataclass
class Report:
    started: float = field(default_factory=time.time)
    pages_ok: int = 0
    pages_failed: int = 0
    blocked: int = 0
    robots_skipped: int = 0
    rows: int = 0
    duplicates: int = 0
    cap_hit: bool = False
    already_seen: int = 0
    first_run: bool | None = None  # set in --new-only mode
    state_file: str | None = None
    empty_fields: dict[str, int] = field(default_factory=dict)
    failures: list[dict] = field(default_factory=list)
    fetch_stats: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        d = {k: v for k, v in self.__dict__.items() if k != "started"}
        d["seconds"] = round(time.time() - self.started, 1)
        if self.rows:
            d["field_fill_rate"] = {k: round(1 - v / self.rows, 3) for k, v in self.empty_fields.items()}
        return d

    def summary(self) -> str:
        parts = [f"{self.pages_ok} page(s) ok", f"{self.rows} row(s)"]
        if self.pages_failed:
            parts.append(f"{self.pages_failed} failed")
        if self.blocked:
            parts.append(f"{self.blocked} blocked")
        if self.robots_skipped:
            parts.append(f"{self.robots_skipped} skipped by robots.txt")
        if self.duplicates:
            parts.append(f"{self.duplicates} duplicate(s) dropped")
        if self.cap_hit:
            parts.append("max-items cap reached")
        if self.first_run:
            parts.append("first --new-only run: every row is new and is now remembered")
        elif self.already_seen:
            parts.append(f"{self.already_seen} already delivered before (skipped)")
        empty = [f"{k} empty in {v}/{self.rows}" for k, v in self.empty_fields.items() if v]
        if empty:
            parts.append("; ".join(empty))
        return ", ".join(parts)


class Collector:
    """Hard cap + de-duplication. Never stores more than max_items, never stores a duplicate."""

    def __init__(
        self, max_items: int | None, dedupe: str | None, report: Report, store: SeenStore | None = None
    ):
        self.max = max_items
        self.dedupe = dedupe
        self.report = report
        self.seen: set = set()
        self.store = store

    @staticmethod
    def identity(row: dict):
        """Stable identity of a row across runs (used by --new-only)."""
        kind = row.get("_kind")
        if kind == "page":
            return ("page", row.get("url"))
        if kind == "license":
            return (
                "license",
                row.get("source"),
                (row.get("name") or "").lower(),
                (row.get("address") or "").lower(),
            )
        if kind == "maps":
            return ("maps", row.get("place_id") or row.get("maps_url"))
        if kind == "contacts":
            return ("contacts", row.get("site"))
        return tuple(
            sorted((k, str(v)) for k, v in row.items() if not k.startswith("_") and k != "source_url")
        )

    def delivered_before(self, row: dict) -> bool:
        """True when --new-only already delivered this row in an earlier run (counts it once)."""
        if self.store is None:
            return False
        key = self._key(row)
        if key is not None and key in self.seen:  # a repeat within this run: count it as a duplicate
            self.report.duplicates += 1
            return True
        if self.store.contains(self.identity(row)):
            self.report.already_seen += 1
            if key is not None:
                self.seen.add(key)
            return True
        return False

    @property
    def full(self) -> bool:
        return self.max is not None and self.report.rows >= self.max

    def _key(self, row: dict):
        if not self.dedupe:
            return None
        if self.dedupe != "auto":
            return row.get(self.dedupe) or None
        return self.identity(row)

    def add(self, row: dict, checked: bool = False) -> bool:
        if self.full:
            self.report.cap_hit = True
            return False
        key = self._key(row)
        if key is not None and key in self.seen:  # repeated within this run
            self.report.duplicates += 1
            return False
        if not checked and self.delivered_before(row):  # delivered by an earlier --new-only run
            return False
        if key is not None:
            self.seen.add(key)
        self.report.rows += 1
        if self.store is not None:
            self.store.add(self.identity(row))
        if row.get("_kind") in ("item", "contacts", "maps", "license"):
            for k, v in row.items():
                if not k.startswith("_") and k != "source_url":
                    self.report.empty_fields.setdefault(k, 0)
                    if v in ("", None, [], {}):
                        self.report.empty_fields[k] += 1
        return True


def _host(u: str) -> str:
    return urlparse(u).netloc.lower().removeprefix("www.")


class Runner:
    def __init__(self, job: Job):
        job.validate()
        self.job = job
        self.report = Report()
        self.store = None
        if job.new_only:
            self.store = SeenStore(job.state_path or default_path(job), job)
            self.report.first_run = self.store.first_run
            self.report.state_file = str(self.store.path)
        self.collector = Collector(job.max_items, job.dedupe, self.report, self.store)
        self.include = re.compile(job.include) if job.include else None
        self.exclude = re.compile(job.exclude) if job.exclude else None
        self._last_fetch = 0.0

    # -- helpers
    def _wanted(self, url: str) -> bool:
        if self.exclude and self.exclude.search(url):
            return False
        return not self.include or bool(self.include.search(url))

    def _polite_wait(self, robots: discover.Robots | None, url: str):
        delay = self.job.delay
        if robots:
            cd = robots.crawl_delay(url)
            if cd:
                delay = max(delay, min(cd, 30))
        wait = self._last_fetch + delay - time.time()
        if wait > 0:
            time.sleep(wait)
        self._last_fetch = time.time()

    def _needs(self, res: FetchResult) -> str | None:
        """In auto mode, an HTTP page that yields nothing for the user's selector gets a browser retry."""
        page = res.page
        if self.job.item and not extract.query(page, self.job.item):
            return f"--item '{self.job.item}' matched nothing in the HTML"
        if self.job.select and not extract.all_values(page, self.job.select):
            return f"--select '{self.job.select}' matched nothing in the HTML"
        return None

    def _final(self, res: FetchResult, url: str) -> str:
        # Archived pages keep their original links, so resolve against the original URL.
        return url if self.job.archive_mode else str(getattr(res.page, "url", "") or url)

    def _fetch_url(self, url: str) -> str:
        if self.job.archive_today:
            return archive.archive_today_url(url, self.job.wayback)
        if self.job.wayback and not archive.is_archive_url(url):
            return archive.snapshot_url(url, self.job.wayback)
        return url

    def _archive_fields(self, res: FetchResult) -> dict:
        if not self.job.archive_mode:
            return {}
        snap = str(getattr(res.page, "url", "") or "")
        return {"snapshot_url": snap.replace("id_/", "/", 1), "snapshot_time": archive.snapshot_time(snap)}

    def _extract(self, res: FetchResult, url: str) -> list[dict]:
        page, final = res.page, self._final(res, url)
        base = {"source_url": final, **self._archive_fields(res)}
        if self.job.item:
            rows = extract.items(page, self.job.item, self.job.fields, final)
            return [{"_kind": "item", **base, **r} for r in rows]
        if self.job.select:
            return [{"_kind": "item", **base, "match": v} for v in extract.all_values(page, self.job.select)]
        rec = extract.page_record(page, final, markdown=self.job.markdown)
        rec["fetched_via"] = res.via
        rec.update(self._archive_fields(res))
        if self.job.fetch.capture_api:
            rec["api"] = res.api
        if res.screenshot:
            rec["screenshot"] = res.screenshot
        return [{"_kind": "page", **rec}]

    # -- contacts mode: one row per site
    def _contacts_for(self, fetcher: Fetcher, robots, start: str, max_subpages: int = 5) -> dict | None:
        res = self._get(fetcher, robots, start)
        if res is None:
            return None
        final = self._final(res, start)
        merged = extract.contacts(res.page, final)
        pages = [final]
        candidates = [
            u
            for u in extract.links(res.page, final)
            if _host(u) == _host(final) and CONTACT_HINT.search(urlparse(u).path) and not SKIP_EXT.search(u)
        ]
        for u in candidates[:max_subpages]:
            sub = self._get(fetcher, robots, u)
            if sub is None:
                continue
            c = extract.contacts(sub.page, u)
            pages.append(u)
            merged["emails"] = sorted(set(merged["emails"]) | set(c["emails"]))
            merged["phones"] = sorted(set(merged["phones"]) | set(c["phones"]))[:50]
            for k, v in c["socials"].items():
                merged["socials"].setdefault(k, [])
                merged["socials"][k] += [x for x in v if x not in merged["socials"][k]]
        title = extract.clean(res.page.css("title::text").get())
        return {
            "_kind": "contacts",
            "source_url": final,
            "site": _host(final),
            "title": title,
            "emails": merged["emails"],
            "phones": merged["phones"],
            "socials": merged["socials"],
            "pages_checked": pages,
        }

    # -- business-licence leads
    def _licenses(self, fetcher: Fetcher) -> Iterator[dict]:
        job = self.job
        since = licenses.parse_since(job.since)
        get = lambda u: fetcher.http(u, retries=2, timeout=max(job.fetch.timeout, 60))  # noqa: E731
        sess = None
        for name in job.licenses:
            src = licenses.resolve(name, job.date_field, job.date_format)
            if self.collector.full:
                break
            try:
                rows = licenses.fetch(get, src, since, job.license_types, limit=job.max_items or 5000)
            except Exception as e:
                self.report.pages_failed += 1
                self.report.failures.append(
                    {"url": src.url, "error": f"{e.__class__.__name__}: {str(e)[:300]}"}
                )
                log.warning("%s: licence feed failed: %s", src.key, e)
                continue
            self.report.pages_ok += 1
            log.info("%s: %d new licence(s) since %s", src.key, len(rows), since.date())
            for row in rows:
                if self.collector.full:
                    break
                out = {"_kind": "license", "source_url": src.url, **row}
                if self.collector.delivered_before(out):  # --new-only: skip before the slow Maps lookup
                    continue
                if job.licenses_enrich and row["name"]:
                    if sess is None:
                        log.warning(maps.MAPS_NOTICE)
                        sess = fetcher._browser_session()
                    self._polite_wait(None, "maps")
                    out.update(self._maps_lookup(sess, row))
                if self.collector.add(out, checked=True):
                    yield out

    def _maps_lookup(self, sess, row: dict) -> dict:
        """Find this licence's location on Google Maps.

        A place counts as this business only when the name matches (>= half its words) AND, when both
        sides have one, the street number matches; a chain's other branch is not this location.
        lead_status: not_on_google (Google answered and nothing matched: hottest), no_website (this
        location is listed without a site), has_website, or lookup_failed (Google could not be read;
        never reported as not_on_google).
        """
        base = {
            "lead_status": "lookup_failed",
            "maps_name": "",
            "website": "",
            "rating": None,
            "reviews_count": None,
            "maps_url": "",
            "maps_match": 0.0,
            "google_note": "",
        }
        street = licenses.street_only(row["address"])
        q = ", ".join(x for x in (row["name"], street, row["city"], row["state"]) if x)
        timeout = self.job.fetch.timeout * 1000 * 2
        try:
            found = maps.search_detail(sess, q, 3, self.job.maps_lang, timeout)
        except Exception as e:
            log.info("%s: Maps search failed (%s)", row["name"], e.__class__.__name__)
            return {**base, "google_note": f"search failed: {e.__class__.__name__}"}
        if found["state"] == "unreadable":
            return {**base, "google_note": "Google page could not be read (block, limited view or slow load)"}
        if found["state"] == "none":
            return {**base, "lead_status": "not_on_google", "google_note": "Google returned no results"}
        best, unreadable, other = 0.0, 0, ""
        for link in found["links"][:3]:
            try:
                place = maps.place(sess, link, timeout)
            except Exception:
                place = None
            if not place:
                unreadable += 1
                continue
            score = max(
                licenses.name_match(row["name"], place["name"]),
                licenses.name_match(row.get("legal_name", ""), place["name"]),
            )
            best = max(best, score)
            if score < 0.5:
                continue
            here = licenses.same_location(row["address"], place["address"])
            if here is False:  # same name, another address: a different branch
                other = other or f"same name at {place['address']} (another location)"
                continue
            out = {
                "lead_status": "has_website" if place["website"] else "no_website",
                "maps_name": place["name"],
                "website": place["website"],
                "rating": place["rating"],
                "reviews_count": place["reviews_count"],
                "maps_url": place["maps_url"],
                "maps_match": score,
                "google_note": "" if here else "street number not checked",
            }
            if not row.get("phone") and place.get("phone"):
                out["phone"] = place["phone"]
            log.info("maps: %s -> %s (%s)", row["name"], place["name"], out["lead_status"])
            return out
        if unreadable and unreadable == len(found["links"][:3]):
            return {**base, "maps_match": best, "google_note": "result pages could not be read"}
        return {
            **base,
            "lead_status": "not_on_google",
            "maps_match": best,
            "google_note": other or "no matching listing in Google's results",
        }

    # -- Google Maps mode
    def _maps(self, fetcher: Fetcher, robots) -> Iterator[dict]:
        job = self.job
        log.warning(maps.MAPS_NOTICE)
        sess = fetcher._browser_session()
        kw = {"proxy": fetcher._proxy()} if job.fetch.proxies else {}
        timeout = job.fetch.timeout * 1000 * 2
        for query in job.urls:
            if self.collector.full:
                break
            if query.startswith("http") and "/maps/place/" in query:
                links = [query]
            else:
                q = query
                if query.startswith("http") and "/maps/search/" in query:
                    q = urlparse(query).path.split("/maps/search/", 1)[1].split("/")[0].replace("+", " ")
                try:
                    links = maps.search(sess, q, job.maps_max, job.maps_lang, timeout, **kw)
                except Exception as e:
                    self.report.pages_failed += 1
                    self.report.failures.append(
                        {"url": query, "error": f"search failed: {e.__class__.__name__}: {str(e)[:200]}"}
                    )
                    log.warning("%s: Maps search failed: %s", query, e)
                    continue
                log.info("%s: %d place(s) found", query, len(links))
            for link in links:
                if self.collector.full:
                    break
                self._polite_wait(None, link)
                try:
                    row = maps.place(sess, link, timeout, **kw)
                except Exception as e:
                    row, err = None, f"{e.__class__.__name__}: {str(e)[:200]}"
                else:
                    err = "place data not found on the page"
                if not row:
                    self.report.pages_failed += 1
                    self.report.failures.append({"url": link, "error": err})
                    log.warning("%s: %s", link[:90], err)
                    continue
                self.report.pages_ok += 1
                if self.collector.delivered_before({"_kind": "maps", **row}):
                    continue
                if job.maps_emails:
                    row["emails"], row["socials"] = [], {}
                    if row.get("website"):
                        c = self._contacts_for(fetcher, robots, row["website"], max_subpages=3)
                        if c:
                            row["emails"], row["socials"] = c["emails"], c["socials"]
                            if not row["phone"] and c["phones"]:
                                row["phone"] = c["phones"][0]
                out = {"_kind": "maps", "source_url": query, **row}
                if self.collector.add(out, checked=True):
                    log.info(
                        "ok %s | %s | %s", row["name"], row.get("phone") or "-", row.get("website") or "-"
                    )
                    yield out

    def _get(self, fetcher: Fetcher, robots, url: str) -> FetchResult | None:
        if robots and not robots.allowed(url):
            log.warning("%s: disallowed by robots.txt (skipped; --ignore-robots only with permission)", url)
            self.report.robots_skipped += 1
            return None
        self._polite_wait(robots, url)
        try:
            res = fetcher.fetch(self._fetch_url(url), needs=self._needs if fetcher.o.mode == "auto" else None)
        except Exception as e:
            self.report.pages_failed += 1
            self.report.failures.append({"url": url, "error": f"{e.__class__.__name__}: {str(e)[:300]}"})
            log.warning("%s: FAILED %s: %s", url, e.__class__.__name__, str(e)[:200])
            return None
        why = res.block_reason()
        if why:
            self.report.blocked += 1
            self.report.failures.append({"url": url, "error": f"blocked: {why}", "via": res.via})
            log.warning(
                "%s: still blocked after %s fetch (%s). Try --cloudflare, --proxy, or --show-browser.",
                url,
                res.via,
                why,
            )
            return None
        if res.status >= 400:
            self.report.pages_failed += 1
            self.report.failures.append({"url": url, "error": f"HTTP {res.status}", "via": res.via})
            log.warning("%s: HTTP %s", url, res.status)
            return None
        self.report.pages_ok += 1
        return res

    # -- main loop
    def run(self) -> Iterator[dict]:
        job = self.job
        with Fetcher(job.fetch) as fetcher:
            robots = None
            if job.respect_robots or job.sitemap:
                robots = discover.Robots(lambda u: fetcher.http(u, retries=0, timeout=10))
            robots_for_checks = robots if job.respect_robots else None

            if job.licenses:
                yield from self._licenses(fetcher)
                self.report.fetch_stats = fetcher.stats
                return

            if job.maps:
                yield from self._maps(fetcher, robots_for_checks)
                self.report.fetch_stats = fetcher.stats
                return

            if job.wayback_list or job.wayback_urls:
                get = lambda u: fetcher.http(u, retries=2, timeout=max(job.fetch.timeout, 60))  # noqa: E731
                for u in job.urls:
                    self._polite_wait(None, u)
                    try:
                        if job.wayback_urls:
                            found = archive.site_urls(
                                get,
                                u,
                                date_from=job.date_from,
                                date_to=job.date_to,
                                limit=job.max_items or 10000,
                            )
                        else:
                            found = archive.snapshots(
                                get,
                                u,
                                date_from=job.date_from,
                                date_to=job.date_to,
                                limit=job.max_items or 1000,
                            )
                    except Exception as e:
                        self.report.pages_failed += 1
                        self.report.failures.append(
                            {"url": u, "error": f"{e.__class__.__name__}: {str(e)[:300]}"}
                        )
                        log.warning("%s: archive lookup failed: %s", u, e)
                        continue
                    self.report.pages_ok += 1
                    log.info("%s: %d archive row(s)", u, len(found))
                    for row in found:
                        row = {"_kind": "archive", "source_url": u, **row}
                        if self.collector.add(row):
                            yield row
                self.report.fetch_stats = fetcher.stats
                return

            if job.contacts:
                for u in job.urls:
                    row = self._contacts_for(fetcher, robots_for_checks, u)
                    if row and self.collector.add(row):
                        yield row
                    if self.collector.full:
                        break
                self.report.fetch_stats = fetcher.stats
                return

            queue: deque[tuple[str, int]] = deque((u, 0) for u in job.urls)
            if job.sitemap:
                for start in job.urls:
                    found = discover.sitemap_urls(
                        lambda u: fetcher.http(u, retries=0, timeout=15), start, robots
                    )
                    log.info("%s: %d URL(s) in sitemaps", start, len(found))
                    queue.extend((u, 1) for u in found if self._wanted(u))
            seen: set[str] = set()
            start_hosts = {_host(u) for u in job.urls}
            if job.crawl or job.sitemap:
                page_limit = job.max_pages
            elif job.next_sel:
                page_limit = job.max_pages * len(job.urls)
            else:
                page_limit = len(job.urls)

            while queue and len(seen) < page_limit and not self.collector.full:
                url, depth = queue.popleft()
                if url in seen:
                    continue
                seen.add(url)
                res = self._get(fetcher, robots_for_checks, url)
                if res is None:
                    continue
                final = self._final(res, url)
                rows = self._extract(res, url)
                kept = 0
                is_start = depth == 0
                if is_start or self._wanted(final) or job.item or job.select:
                    for row in rows:
                        if self.collector.add(row):
                            kept += 1
                            yield row
                log.info(
                    "ok %s via=%s status=%s rows=%d%s",
                    final,
                    res.via,
                    res.status,
                    kept,
                    f" (switched: {res.escalated_because})" if res.escalated_because else "",
                )

                if job.next_sel:
                    nxt = extract.first(
                        res.page,
                        job.next_sel
                        if "::" in job.next_sel or extract._is_xpath(job.next_sel)
                        else job.next_sel + "::attr(href)",
                    )
                    if nxt:
                        queue.appendleft((urljoin(final, nxt), depth))
                if job.crawl and depth < job.max_depth:
                    for link in extract.links(res.page, final):
                        if _host(link) in start_hosts and link not in seen and not SKIP_EXT.search(link):
                            if not self.exclude or not self.exclude.search(link):
                                queue.append((link, depth + 1))
            self.report.fetch_stats = fetcher.stats


def run(job: Job) -> tuple[list[dict], Report]:
    """Run a job to completion and return (rows, report)."""
    r = Runner(job)
    rows = list(r.run())
    if r.store is not None:  # the caller has the rows now, so they count as delivered
        r.store.save()
    return rows, r.report
