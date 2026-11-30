"""Google Maps: search a phrase ("dentists in Lahore") and get one row per business.

How it works
  1. Open the Maps search page in the stealth browser, accept/reject the consent wall if shown,
     scroll the results feed until enough places are listed (or the list ends).
  2. Open each place and read Google's own place record from ``window.APP_INITIALIZATION_STATE``.
     That JSON is much steadier than the page's CSS classes, which change often.
  3. Optionally visit each business website for emails and social profiles (``enrich=True``).

The array positions of the place record were ported from gosom/google-maps-scraper (MIT,
github.com/gosom/google-maps-scraper, gmaps/entry.go) and re-checked live on 2026-11-29.

Google's robots.txt disallows /maps/ and Google's Terms forbid automated access. Use it at your own
risk; expect CAPTCHAs or blocks at volume, which residential proxies reduce but do not remove.
"""

from __future__ import annotations

import json
import logging
import re
from urllib.parse import parse_qs, quote_plus, urlparse

log = logging.getLogger("scrape_any")

MAPS_NOTICE = (
    "Google Maps mode: Google's robots.txt disallows /maps/ and its Terms forbid automated access. "
    "You are responsible for how you use this data."
)

STATE_JS = """() => {
  const s = window.APP_INITIALIZATION_STATE;
  if (!s || !s[3]) return null;
  for (const k of Object.keys(s[3])) {
    const a = s[3][k];
    if (Array.isArray(a)) for (const i of [6, 5]) {
      const it = a[i];
      if (typeof it === 'string' && it.startsWith(")]}'")) return it;
    }
  }
  return null;
}"""

CONSENT_SELECTORS = (
    'form[action*="consent"] button[aria-label*="Reject"]',
    'form[action*="consent"] button[aria-label*="Accept"]',
    'button[aria-label="Reject all"]',
    'button[aria-label="Accept all"]',
)
END_TEXT = "reached the end of the list"
PLACE_ID_RE = re.compile(r"!1s(0x[0-9a-f]+:0x[0-9a-f]+)")


def search_url(query: str, lang: str = "en") -> str:
    return f"https://www.google.com/maps/search/{quote_plus(query)}?hl={lang}"


def _at(a, *path):
    for i in path:
        if not isinstance(a, list) or i >= len(a) or a[i] is None:
            return None
        a = a[i]
    return a


def _actual_url(u):
    if isinstance(u, str) and u.startswith("/url?"):
        return parse_qs(urlparse(u).query).get("q", [u])[0]
    return u or ""


def _hours(d) -> dict[str, str]:
    out = {}
    items = _at(d, 203, 0) or _at(d, 34, 1) or []
    for it in items:
        day = _at(it, 0)
        if not isinstance(day, str):
            continue
        slots = _at(it, 3)
        if isinstance(slots, list) and slots:
            times = [s[0] for s in slots if isinstance(s, list) and s and isinstance(s[0], str)]
        else:  # older layout: [day, [times...]]
            times = [t for t in (_at(it, 1) or []) if isinstance(t, str)]
        out[day] = ", ".join(t.replace(" ", " ").replace(" ", " ") for t in times)
    return out


def parse_place(raw: str, url: str = "") -> dict | None:
    """Turn Google's place JSON (the string that starts with )]}') into a flat dict."""
    raw = (raw or "").strip()
    if raw.startswith(")]}'"):
        raw = raw[4:]
    try:
        jd = json.loads(raw)
    except ValueError:
        return None
    d = _at(jd, 6)
    if not isinstance(d, list):
        return None
    name = _at(d, 11) or ""
    cats = [c for c in (_at(d, 13) or []) if isinstance(c, str)]
    address = (_at(d, 18) or "").strip()
    if name:  # Google often repeats the business name inside the address
        address = re.sub(r"(^|,\s*)" + re.escape(name) + r"\s*,\s*", r"\1", address, count=1).strip(" ,")
    status = _at(d, 34, 4, 4) or _at(d, 88, 0) or ""
    lat, lng = _at(d, 9, 2), _at(d, 9, 3)
    return {
        "name": name,
        "category": cats[0] if cats else "",
        "categories": cats,
        "address": address,
        "phone": _at(d, 178, 0, 0) or "",
        "website": _actual_url(_at(d, 7, 0)),
        "rating": _at(d, 4, 7),
        "reviews_count": int(_at(d, 4, 8) or 0),
        "price_range": _at(d, 4, 2) or "",
        "status": status if isinstance(status, str) else "",
        "description": _at(d, 32, 1, 1) or "",
        "hours": _hours(d),
        "latitude": lat,
        "longitude": lng,
        "plus_code": _at(d, 183, 2, 2, 0) or "",
        "timezone": _at(d, 30) or "",
        "place_id": _at(d, 78) or "",
        "data_id": _at(d, 10) or "",
        "thumbnail": _at(d, 72, 0, 1, 6, 0) or "",
        "reviews_url": _at(d, 4, 3, 0) or "",
        "maps_url": url,
    }


def _consent(page) -> None:
    if "consent.google" not in page.url:
        return
    for sel in CONSENT_SELECTORS:
        try:
            btn = page.locator(sel).first
            if btn.count():
                btn.click(timeout=4000)
                page.wait_for_load_state("domcontentloaded")
                return
        except Exception:
            continue


def _place_links(page) -> list[str]:
    hrefs = page.eval_on_selector_all('a[href*="/maps/place/"]', "els => els.map(e => e.href)")
    seen, out = set(), []
    for h in hrefs:
        m = PLACE_ID_RE.search(h)  # the same place can be linked with different names or params
        key = m.group(1) if m else h.split("?")[0]
        if key not in seen:
            seen.add(key)
            out.append(h)
    return out


NO_RESULTS_TEXT = ("can't find", "can\u2019t find", "no results found", "did not match any")


def search_detail(
    sess, query: str, max_results: int = 20, lang: str = "en", timeout_ms: int = 60000, **fetch_kw
) -> dict:
    """Place URLs for a Maps search, and what the page showed.

    state: "results" (a result list), "single" (Google jumped to one place), "none" (Google said it found
    nothing), or "unreadable" (neither: a block, a limited view or a slow load). Callers must not treat
    "unreadable" as "this business is not on Google".
    """
    found: dict = {"links": [], "state": "unreadable"}

    def action(page):
        _consent(page)
        if "/maps/place/" in page.url:  # Google jumped straight to a single place
            found.update(links=[page.url], state="single")
            return page
        # Wait for a definite answer. A place heading can render ~2 s before Google redirects a
        # one-result search to the place URL, so a heading alone is not an answer.
        for _ in range(48):
            if "/maps/place/" in page.url:
                found.update(links=[page.url], state="single")
                return page
            if page.locator('div[role="feed"]').count():
                break
            try:
                if any(t in page.inner_text("body")[:3000].lower() for t in NO_RESULTS_TEXT):
                    found["state"] = "none"
                    return page
            except Exception:
                pass
            page.wait_for_timeout(250)
        if not page.locator('div[role="feed"]').count():
            body = ""
            try:
                body = page.inner_text("body")[:3000].lower()
            except Exception:
                pass
            links = _place_links(page)
            if links:
                found.update(links=links, state="results")
            elif any(t in body for t in NO_RESULTS_TEXT):
                found["state"] = "none"
            return page
        feed = page.locator('div[role="feed"]')
        last, stuck = 0, 0
        for _ in range(200):
            links = _place_links(page)
            if len(links) >= max_results or page.locator(f"text={END_TEXT}").count():
                break
            stuck = stuck + 1 if len(links) == last else 0
            if stuck >= 6:
                break
            last = len(links)
            try:
                feed.evaluate("el => el.scrollBy(0, el.scrollHeight)")
            except Exception:
                break
            page.wait_for_timeout(1300)
        links = _place_links(page)
        found.update(links=links, state="results" if links else "none")
        return page

    sess.fetch(
        search_url(query, lang), page_action=action, timeout=timeout_ms, network_idle=False, **fetch_kw
    )
    found["links"] = found["links"][:max_results]
    return found


def search(
    sess, query: str, max_results: int = 20, lang: str = "en", timeout_ms: int = 60000, **fetch_kw
) -> list[str]:
    """Place URLs for a Maps search, scrolling the result list as needed."""
    return search_detail(sess, query, max_results, lang, timeout_ms, **fetch_kw)["links"]


def place(sess, url: str, timeout_ms: int = 60000, **fetch_kw) -> dict | None:
    got: dict = {}

    def action(page):
        _consent(page)
        for _ in range(60):
            try:
                # Patchright evaluates in an isolated world by default, which cannot see page globals.
                raw = page.evaluate(STATE_JS, isolated_context=False)
            except TypeError:  # plain Playwright has no isolated_context argument
                raw = page.evaluate(STATE_JS)
            except Exception:
                raw = None
            if raw:
                got["raw"] = raw
                break
            page.wait_for_timeout(250)
        got["url"] = page.url
        return page

    sess.fetch(url, page_action=action, timeout=timeout_ms, network_idle=False, **fetch_kw)
    if not got.get("raw"):
        return None
    return parse_place(got["raw"], url.split("?")[0])
