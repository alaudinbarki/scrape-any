"""Main-content extraction and Markdown conversion.

A typical page is mostly menus, cookie banners, related links and footers. Converting the whole page
gives an LLM or a reader mostly navigation. So we score candidate containers by the text they hold
outside links (menus are almost all links), plus a bonus per paragraph, and pick the smallest
container that still holds most of the page's prose. If nothing scores, we fall back to <body>.
"""

from __future__ import annotations

import re

import lxml.html
from markdownify import markdownify

NOISE_TAGS = (
    "script",
    "style",
    "noscript",
    "iframe",
    "svg",
    "canvas",
    "form",
    "button",
    "input",
    "select",
    "textarea",
    "nav",
    "header",
    "footer",
    "aside",
    "template",
)
NOISE_XPATH = (
    "//*[@role='navigation' or @role='banner' or @role='contentinfo' or @aria-hidden='true']"
    " | //*[contains(concat(' ', normalize-space(@class), ' '), ' cookie ')"
    " or contains(@class, 'cookie-banner') or contains(@class, 'newsletter') or contains(@class, 'sidebar')"
    " or contains(@class, 'advert') or contains(@class, 'social-share') or contains(@id, 'cookie')]"
)
CANDIDATES = (
    "//article",
    "//main",
    "//*[@role='main']",
    "//*[@itemprop='articleBody']",
    "//*[contains(@class,'post-content') or contains(@class,'article-content') or contains(@class,'entry-content')"
    " or contains(@class,'markdown-body') or contains(@class,'prose')]",
    "//*[@id='content' or @id='main' or @id='main-content']",
    "//*[contains(@class,'content')]",
    "//section",
    "//div",
)
WS = re.compile(r"\s+")


def _len(s: str) -> int:
    return len(WS.sub(" ", s).strip())


def prose_score(el) -> int:
    total = _len(el.text_content())
    link_text = sum(_len(a.text_content()) for a in el.iter("a"))
    paragraphs = sum(1 for _ in el.iter("p"))
    return total - link_text + paragraphs * 40


def clean_tree(html: str):
    doc = lxml.html.fromstring(html or "<html><body></body></html>")
    for el in list(doc.iter(*NOISE_TAGS)):
        el.drop_tree()
    for el in doc.xpath(NOISE_XPATH):
        if el.getparent() is not None and el.tag not in ("html", "body"):
            el.drop_tree()
    return doc


def pick_main(html: str):
    """Return the lxml element holding the page's main content."""
    doc = clean_tree(html)
    body = doc.find(".//body")
    if body is None:
        body = doc
    body_score = max(prose_score(body), 1)
    best, best_len = body, _len(body.text_content())
    seen = set()
    for xp in CANDIDATES:
        for el in doc.xpath(xp):
            if id(el) in seen:
                continue
            seen.add(id(el))
            score = prose_score(el)
            # Keep the smallest container that still holds >= 70% of the page's prose.
            if score >= 0.7 * body_score:
                size = _len(el.text_content())
                if size < best_len:
                    best, best_len = el, size
    return best


def main_html(html: str) -> str:
    el = pick_main(html)
    return lxml.html.tostring(el, encoding="unicode")


def main_text(html: str) -> str:
    el = pick_main(html)
    return WS.sub(" ", el.text_content()).strip()


def to_markdown(html: str, base_url: str = "") -> str:
    """Main content of the page as clean Markdown with absolute links."""
    el = pick_main(html)
    if base_url:
        try:
            el.make_links_absolute(base_url, resolve_base_href=True)
        except Exception:
            pass
    md = markdownify(lxml.html.tostring(el, encoding="unicode"), heading_style="ATX", bullets="-")
    md = re.sub(r"[ \t]+\n", "\n", md)
    return re.sub(r"\n{3,}", "\n\n", md).strip()
