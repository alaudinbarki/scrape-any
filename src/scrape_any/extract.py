"""Turn a parsed page into data: a full page record, repeated items, selector matches, or contacts.

Selectors
  - CSS by default, with Scrapling pseudo-elements: ``h1::text``, ``a::attr(href)``.
  - XPath when the selector starts with ``/`` or ``(``, or is prefixed with ``xpath:``.
  - A plain element selector returns the element's visible text.
  - Append ``|re:<regex>`` to keep only the first regex match (or group 1 if the regex has a group),
    e.g. ``price=.price|re:[\\d.,]+``.
"""

from __future__ import annotations

import json
import re
from urllib.parse import urldefrag, urljoin, urlparse

from . import content

WS = re.compile(r"\s+")
EMAIL_RE = re.compile(r"(?<![\w.+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,24}\b")
PHONE_RE = re.compile(r"(?<![\w/=.#-])\+?\(?\d[\d\s().-]{6,20}\d(?![\w/-])")
DATE_LIKE = re.compile(r"^\d{4}[-./]\d{1,2}[-./]\d{1,2}$|^\d{1,2}[-./]\d{1,2}[-./]\d{2,4}$")
FAKE_EMAIL_PARTS = (
    "example.com",
    "domain.com",
    "email.com",
    "yourcompany",
    "sentry",
    "wixpress.com",
    "@2x",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".svg",
)
SOCIAL_HOSTS = {
    "linkedin": ("linkedin.com",),
    "twitter": ("twitter.com", "x.com"),
    "facebook": ("facebook.com", "fb.com"),
    "instagram": ("instagram.com",),
    "youtube": ("youtube.com", "youtu.be"),
    "tiktok": ("tiktok.com",),
    "github": ("github.com",),
    "pinterest": ("pinterest.com",),
    "telegram": ("t.me",),
    "whatsapp": ("wa.me", "api.whatsapp.com"),
}
LINK_FIELD = re.compile(r"(url|link|href|image|img|src|logo|photo|thumbnail)", re.I)


def clean(v) -> str:
    return WS.sub(" ", str(v)).strip() if v is not None else ""


def _split_filter(sel: str):
    if "|re:" in sel:
        sel, rx = sel.split("|re:", 1)
        return sel.strip(), re.compile(rx)
    return sel.strip(), None


def _apply_re(value: str, rx):
    if not rx or not value:
        return value
    m = rx.search(value)
    if not m:
        return ""
    return m.group(1) if m.groups() else m.group(0)


def _is_xpath(sel: str) -> bool:
    return sel.startswith(("/", "(", "xpath:"))


def query(node, sel: str):
    """Run a CSS or XPath selector; returns Scrapling Selectors (elements or text handlers)."""
    if sel.startswith("xpath:"):
        return node.xpath(sel[6:])
    if _is_xpath(sel):
        return node.xpath(sel)
    return node.css(sel)


def _value(match) -> str:
    # Text/attribute results are TextHandler strings; elements need their visible text.
    if isinstance(match, str):
        return clean(match)
    get_text = getattr(match, "get_all_text", None)
    return clean(get_text(strip=True)) if get_text else clean(match)


def first(node, sel: str) -> str:
    sel, rx = _split_filter(sel)
    res = query(node, sel)
    for m in res:
        v = _apply_re(_value(m), rx)
        if v:
            return v
    return ""


def all_values(node, sel: str) -> list[str]:
    sel, rx = _split_filter(sel)
    out = []
    for m in query(node, sel):
        v = _apply_re(_value(m), rx)
        if v:
            out.append(v)
    return out


def absolutize(base: str, value: str) -> str:
    if value and not value.startswith(("http://", "https://", "data:", "mailto:", "tel:")):
        return urljoin(base, value)
    return value


def links(page, base: str) -> list[str]:
    seen, out = set(), []
    for h in page.css("a::attr(href)").getall():
        h = str(h).strip()
        if not h or h.startswith(("javascript:", "mailto:", "tel:", "#", "data:")):
            continue
        u = urldefrag(urljoin(base, h))[0]
        if u.startswith(("http://", "https://")) and u not in seen:
            seen.add(u)
            out.append(u)
    return out


def meta(page, *names: str) -> str:
    for n in names:
        v = (
            page.css(f'meta[name="{n}"]::attr(content)').get()
            or page.css(f'meta[property="{n}"]::attr(content)').get()
        )
        if v:
            return clean(v)
    return ""


def tables(page) -> list[list[list[str]]]:
    out = []
    for t in page.css("table"):
        rows = []
        for tr in t.css("tr"):
            cells = [clean(c.get_all_text(strip=True)) for c in tr.css("th, td")]
            if any(cells):
                rows.append(cells)
        if len(rows) > 1:
            out.append(rows)
    return out


def jsonld(page) -> list:
    out = []
    for s in page.css('script[type="application/ld+json"]::text').getall():
        try:
            out.append(json.loads(str(s)))
        except (ValueError, TypeError):
            continue
    return out


def emails(html: str) -> list[str]:
    found = set()
    for e in EMAIL_RE.findall(html.replace("%40", "@")):
        low = e.lower().rstrip(".")
        if not any(p in low for p in FAKE_EMAIL_PARTS):
            found.add(low)
    return sorted(found)


def _looks_like_phone(m: str) -> bool:
    digits = sum(c.isdigit() for c in m)
    if not 9 <= digits <= 15 or DATE_LIKE.match(m.strip()):
        return False
    groups = [g for g in re.split(r"[\s().-]+", m) if g]
    # Phone numbers are written in a few groups, or as one run that starts with + or 0.
    if len(groups) == 1:
        return m.startswith(("+", "0")) or digits in (10, 11)
    return len(groups) <= 5 and all(len(g.lstrip("+")) <= 8 for g in groups)


def phones(text: str, html: str = "") -> list[str]:
    found = {re.sub(r"\s+", " ", m).strip() for m in PHONE_RE.findall(text) if _looks_like_phone(m)}
    for tel in re.findall(r'href=["\']tel:([^"\']+)', html, re.I):
        tel = clean(tel)
        if 7 <= sum(c.isdigit() for c in tel) <= 15:
            found.add(tel)
    return sorted(found)[:50]


def socials(all_links: list[str]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for u in all_links:
        host = urlparse(u).netloc.lower().removeprefix("www.").removeprefix("m.")
        for name, hosts in SOCIAL_HOSTS.items():
            if any(host == h or host.endswith("." + h) for h in hosts):
                path = urlparse(u).path.strip("/")
                if path and not path.startswith(("share", "sharer", "intent", "dialog", "plugins")):
                    out.setdefault(name, [])
                    if u not in out[name]:
                        out[name].append(u)
    return out


def page_record(page, url: str, *, markdown: bool = False) -> dict:
    """Everything useful on a page, as one dict."""
    html = str(page.html_content)
    final = url  # the caller decides (archived pages report their original URL)
    text = clean(page.get_all_text(separator=" ", strip=True))
    page_links = links(page, final)
    rec = {
        "url": final,
        "status": getattr(page, "status", None),
        "title": clean(page.css("title::text").get()),
        "description": meta(page, "description", "og:description", "twitter:description"),
        "canonical": absolutize(final, clean(page.css('link[rel="canonical"]::attr(href)').get())),
        "language": clean(page.css("html::attr(lang)").get()),
        "h1": [v for v in (clean(h) for h in page.css("h1::text").getall()) if v],
        "h2": [v for v in (clean(h) for h in page.css("h2::text").getall()) if v][:50],
        "og_image": absolutize(final, meta(page, "og:image", "twitter:image")),
        "emails": emails(html),
        "phones": phones(text, html),
        "socials": socials(page_links),
        "links": page_links,
        "images": [absolutize(final, str(s)) for s in page.css("img::attr(src)").getall() if str(s).strip()][
            :200
        ],
        "tables": tables(page),
        "jsonld": jsonld(page),
        "text": content.main_text(html) or text,
        "word_count": len(text.split()),
    }
    if markdown:
        rec["markdown"] = content.to_markdown(html, final)
    return rec


def items(page, item_sel: str, fields: list[tuple[str, str]], base: str) -> list[dict]:
    """Repeated records: one dict per element matching ``item_sel``."""
    rows = []
    for node in query(page, item_sel):
        row = {}
        for name, sel in fields:
            v = first(node, sel)
            if v and LINK_FIELD.search(name):
                v = absolutize(base, v)
            row[name] = v
        if any(row.values()):
            rows.append(row)
    return rows


def contacts(page, url: str) -> dict:
    html = str(page.html_content)
    text = clean(page.get_all_text(separator=" ", strip=True))
    return {"emails": emails(html), "phones": phones(text, html), "socials": socials(links(page, url))}
