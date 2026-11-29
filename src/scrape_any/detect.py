"""Decide whether a fetched page is real content, a bot wall, or an empty JavaScript shell.

Auto mode uses these checks to switch from the fast HTTP fetcher to the stealth browser.
Every check is pure: it looks only at the status code, the HTML and the visible text.
"""

from __future__ import annotations

BLOCK_STATUS = {401, 403, 407, 429, 503}

# Strong markers: they only appear on challenge or captcha pages.
STRONG_MARKERS = (
    "cf-chl-",
    "challenge-platform",
    "just a moment...",
    "attention required! | cloudflare",
    "cf-turnstile",
    "px-captcha",
    "_pxhd",
    "captcha-delivery.com",
    "datadome",
    "request unsuccessful. incapsula",
    "/_incapsula_resource",
    "awswaf",
    "sec-if-cpt-container",
)
# Weak markers: also found on normal pages, so they count only when the page has little text.
WEAK_MARKERS = (
    "access denied",
    "are you a robot",
    "verify you are human",
    "unusual traffic",
    "g-recaptcha",
    "h-captcha",
    "hcaptcha.com",
    "enable cookies",
)
JS_MARKERS = (
    "enable javascript",
    "you need to enable javascript",
    "requires javascript",
    "javascript is required",
    "please turn on javascript",
    'id="__next"',
    'id="__nuxt"',
    'id="root"></div>',
    'id="app"></div>',
    "ng-version=",
    "data-reactroot",
    "window.__initial_state__",
)


def block_reason(status: int, html: str, text: str) -> str | None:
    """Return why the page looks like a bot wall, or None if it looks like real content."""
    if status in BLOCK_STATUS:
        return f"HTTP {status}"
    head = html[:30000].lower()
    for m in STRONG_MARKERS:
        if m in head:
            return f"bot-protection marker '{m}'"
    if len(text) < 1500:
        for m in WEAK_MARKERS:
            if m in head:
                return f"challenge marker '{m}' on a near-empty page"
    return None


def js_reason(html: str, text: str) -> str | None:
    """Return why the page probably needs JavaScript to render, or None."""
    low = html.lower()
    scripts = low.count("<script")
    if len(text) < 250 and (scripts >= 2 or any(m in low for m in JS_MARKERS)):
        return "page has almost no text without JavaScript"
    if len(text) < 800 and scripts >= 15:
        return "page is mostly scripts"
    return None
