"""Fetching with automatic escalation: fast HTTP first, a real stealth browser when the page needs it.

auto     HTTP (Chrome TLS fingerprint + realistic headers). Switch to the stealth browser when the
         response is a bot wall, an empty JavaScript shell, or fails the caller's own check
         (for example: an --item selector that matched nothing).
http     HTTP only. Fastest; never opens a browser.
browser  Stealth Chromium only (Scrapling). One browser is reused for the whole run.

Browser-only features (they switch auto mode straight to the browser):
  capture_api   record the JSON responses the page loads in the background (XHR / fetch). Web apps
                usually render from these, so they hold the cleanest, most complete data.
  screenshot    save a full-page PNG of what a person would see.
  profile_dir   a persistent browser profile: log in once with --show-browser, reuse the session.
"""

from __future__ import annotations

import itertools
import json
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from . import detect

log = logging.getLogger("scrape_any")


def _ca_bundle():
    try:
        import certifi

        return certifi.where()
    except ImportError:  # pragma: no cover
        return True


def quiet_scrapling(level: int = logging.ERROR) -> None:
    """Scrapling sets its own logger to INFO when first imported; force our level after that."""
    try:
        from scrapling.core.utils._utils import setup_logger

        lg = setup_logger()
    except Exception:
        lg = logging.getLogger("scrapling")
    lg.setLevel(level)
    lg.propagate = False


JSON_TYPES = ("application/json", "+json", "text/json", "application/graphql")


@dataclass
class FetchOptions:
    mode: str = "auto"  # auto | http | browser
    timeout: int = 30  # seconds
    retries: int = 2
    proxies: list[str] = field(default_factory=list)
    headers: dict[str, str] = field(default_factory=dict)
    cookies: dict[str, str] = field(default_factory=dict)
    cloudflare: bool = False
    wait_selector: str | None = None
    wait_ms: int = 0
    scroll: int = 0
    show_browser: bool = False
    block_resources: bool = False
    capture_api: bool = False
    api_filter: str | None = None  # regex on captured request URLs
    screenshot_dir: str | None = None
    profile_dir: str | None = None
    real_chrome: bool = False
    locale: str | None = None

    @property
    def browser_required(self) -> bool:
        return bool(self.capture_api or self.screenshot_dir or self.profile_dir)


@dataclass
class FetchResult:
    page: object  # scrapling Response
    via: str  # "http" | "browser"
    escalated_because: str | None = None
    api: list[dict] = field(default_factory=list)
    screenshot: str | None = None

    @property
    def status(self) -> int:
        return int(getattr(self.page, "status", 0) or 0)

    @property
    def html(self) -> str:
        return str(self.page.html_content)

    @property
    def text(self) -> str:
        return str(self.page.get_all_text(separator=" ", strip=True) or "")

    def block_reason(self) -> str | None:
        return detect.block_reason(self.status, self.html, self.text)


def _shot_name(url: str) -> str:
    p = urlparse(url)
    return (re.sub(r"[^A-Za-z0-9]+", "-", p.netloc + p.path).strip("-")[:120] or "page").lower() + ".png"


class Fetcher:
    def __init__(self, opts: FetchOptions):
        self.o = opts
        self._proxy_cycle = itertools.cycle(opts.proxies) if opts.proxies else None
        self._session = None
        self.stats = {"http": 0, "browser": 0, "escalations": 0, "errors": 0}

    # -- lifecycle
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        if self._session is not None:
            try:
                self._session.__exit__(None, None, None)
            except Exception:
                pass
            self._session = None

    def _proxy(self):
        return next(self._proxy_cycle) if self._proxy_cycle else None

    # -- HTTP
    def http(self, url: str, *, retries: int | None = None, timeout: int | None = None):
        from scrapling.fetchers import Fetcher as HttpFetcher

        kw = {
            "stealthy_headers": True,
            "impersonate": "chrome",
            "follow_redirects": True,
            # curl_cffi's built-in CA list lacks some current roots (e.g. GlobalSign Root R46, used by
            # data.cityofchicago.org); certifi's bundle has them. Verification stays on.
            "verify": _ca_bundle(),
            "retries": self.o.retries if retries is None else retries,
            "timeout": timeout or self.o.timeout,
        }
        if self.o.headers:
            kw["headers"] = dict(self.o.headers)
        if self.o.cookies:
            kw["cookies"] = dict(self.o.cookies)
        proxy = self._proxy()
        if proxy:
            kw["proxy"] = proxy
        self.stats["http"] += 1
        return HttpFetcher.get(url, **kw)

    # -- browser
    def _browser_session(self):
        if self._session is None:
            from scrapling.fetchers import StealthySession

            kw = {
                "headless": not self.o.show_browser,
                "block_webrtc": True,
                "timeout": self.o.timeout * 1000,
                "disable_resources": self.o.block_resources and not self.o.screenshot_dir,
                "record_requests": self.o.capture_api,
                "real_chrome": self.o.real_chrome,
            }
            if self.o.profile_dir:
                Path(self.o.profile_dir).mkdir(parents=True, exist_ok=True)
                kw["user_data_dir"] = str(Path(self.o.profile_dir).expanduser().resolve())
            if self.o.locale:
                kw["locale"] = self.o.locale
            self._session = StealthySession(**kw)
            self._session.__enter__()
        return self._session

    def _page_action(self, url: str, holder: dict):
        scroll, wait_ms, shot_dir = self.o.scroll, self.o.wait_ms, self.o.screenshot_dir
        if not (scroll or shot_dir):
            return None

        def action(pw_page):
            for _ in range(scroll):
                pw_page.mouse.wheel(0, 5000)
                pw_page.wait_for_timeout(max(wait_ms, 1000))
            if shot_dir:
                d = Path(shot_dir)
                d.mkdir(parents=True, exist_ok=True)
                path = d / _shot_name(url)
                pw_page.screenshot(path=str(path), full_page=True)
                holder["screenshot"] = str(path)
            return pw_page

        return action

    def _captured(self, sess, after_id: int) -> list[dict]:
        out = []
        rx = re.compile(self.o.api_filter) if self.o.api_filter else None
        for rec in sess.network.search(after_id=after_id, limit=None, include_static=False):
            ctype = str((rec.headers or {}).get("content-type", "")).lower()
            if rx and not rx.search(rec.url):
                continue
            if not any(t in ctype for t in JSON_TYPES):
                continue
            body = rec.body
            if isinstance(body, bytes):
                body = body.decode("utf-8", "replace")
            try:
                data = json.loads(body) if body else None
            except (ValueError, TypeError):
                continue
            out.append({"url": rec.url, "method": rec.method, "status": rec.status, "data": data})
        return out

    def browser(self, url: str, *, cloudflare: bool | None = None) -> FetchResult:
        sess = self._browser_session()
        kw = {
            "network_idle": True,
            "solve_cloudflare": self.o.cloudflare if cloudflare is None else cloudflare,
            "timeout": self.o.timeout * 1000,
        }
        headers = dict(self.o.headers)
        if self.o.cookies:  # browser cookies need a domain; a Cookie header works for any site
            headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in self.o.cookies.items())
        if headers:
            kw["extra_headers"] = headers
        if self.o.wait_selector:
            kw["wait_selector"] = self.o.wait_selector
        if self.o.wait_ms:
            kw["wait"] = self.o.wait_ms
        holder: dict = {}
        action = self._page_action(url, holder)
        if action:
            kw["page_action"] = action
        proxy = self._proxy()
        if proxy:
            kw["proxy"] = proxy
        after = sess.network.last_id if self.o.capture_api else 0
        self.stats["browser"] += 1
        page = sess.fetch(url, **kw)
        api = self._captured(sess, after) if self.o.capture_api else []
        return FetchResult(page, "browser", api=api, screenshot=holder.get("screenshot"))

    # -- the one call everything uses
    def fetch(self, url: str, needs: Callable[[FetchResult], str | None] | None = None) -> FetchResult:
        """Fetch ``url``. ``needs`` may return a reason string when an HTTP result is not good enough."""
        reason = None
        if self.o.mode == "http" or (self.o.mode == "auto" and not self.o.browser_required):
            try:
                res = FetchResult(self.http(url), "http")
                if self.o.mode == "http":
                    return res
                reason = (
                    res.block_reason()
                    or detect.js_reason(res.html, res.text)
                    or (needs(res) if needs else None)
                )
                if not reason:
                    return res
            except Exception as e:
                if self.o.mode == "http":
                    self.stats["errors"] += 1
                    raise
                reason = f"HTTP request failed ({e.__class__.__name__})"
            log.info("%s: %s -> switching to stealth browser", url, reason)
            self.stats["escalations"] += 1

        res = self.browser(url)
        res.escalated_because = reason
        br = res.block_reason()
        if br and not self.o.cloudflare and "cloudflare" in (br + res.html[:8000]).lower():
            log.info("%s: Cloudflare challenge -> retrying with the challenge solver", url)
            res = self.browser(url, cloudflare=True)
            res.escalated_because = reason
        return res
