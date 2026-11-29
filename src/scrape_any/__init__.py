"""scrape-any: scrape any website from one command or one function call.

>>> from scrape_any import scrape
>>> page = scrape("https://example.com")[0]                     # full page record
>>> rows = scrape("https://quotes.toscrape.com", item=".quote",
...               fields={"text": ".text", "author": ".author"}, next_sel="li.next a")
"""

from __future__ import annotations

__version__ = "0.3.0"

from .crawler import Job, Report, Runner, run  # noqa: E402
from .fetcher import FetchOptions  # noqa: E402

__all__ = ["scrape", "Job", "Runner", "Report", "FetchOptions", "run", "__version__"]


def scrape(urls, *, fields: dict[str, str] | None = None, mode: str = "auto", report: bool = False, **job_kw):
    """Scrape one URL or a list of URLs and return rows (and the run report when ``report=True``).

    Keyword arguments are the fields of :class:`Job` (item, select, next_sel, crawl, sitemap, contacts,
    markdown, max_pages, max_items, include, exclude, delay, respect_robots, ...). Fetch options
    (timeout, proxies, headers, cookies, cloudflare, wait_selector, scroll, ...) may be passed too.
    """
    if isinstance(urls, str):
        urls = [urls]
    urls = urls or []
    from .fetcher import quiet_scrapling

    quiet_scrapling()
    fetch_keys = set(FetchOptions.__dataclass_fields__)
    fetch_kw = {k: job_kw.pop(k) for k in list(job_kw) if k in fetch_keys}
    job = Job(
        urls=list(urls),
        fetch=FetchOptions(mode=mode, **fetch_kw),
        fields=list((fields or {}).items()),
        **job_kw,
    )
    rows, rep = run(job)
    clean = [{k: v for k, v in r.items() if not k.startswith("_")} for r in rows]
    return (clean, rep) if report else clean
