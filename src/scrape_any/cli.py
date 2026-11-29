"""Command line interface. Run ``scrape-any --help`` for every option with examples."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from . import __version__, output
from .crawler import Job, Runner
from .fetcher import FetchOptions, quiet_scrapling

EXAMPLES = """\
examples:
  scrape-any example.com                                   everything on one page, as JSON
  scrape-any https://blog.example.com/post -F md           the article as clean Markdown
  scrape-any https://shop.example.com/c/shoes \\
      --item ".product" --field name=h2 --field price=".price|re:[\\d.,]+" \\
      --field url="a::attr(href)" --next "a.next" -F csv -o shoes.csv
  scrape-any https://docs.example.com --crawl --max-pages 200 -F llms -o pack/
  scrape-any https://example.com --sitemap --include "/blog/" -F jsonl -o blog.jsonl
  scrape-any -f sites.txt --contacts -F csv -o leads.csv   emails, phones, socials per site
  scrape-any https://spa.example.com --mode browser --wait ".results" --scroll 5
  scrape-any https://app.example.com --capture-api --api-filter "/api/" -o app.json
  scrape-any https://example.com --screenshot shots/       full-page PNG, like a person sees it
  scrape-any https://site.com/account --profile ~/.scrape-any/site --show-browser   log in once
  scrape-any example.com --wayback 2015                   the page as archived in 2015
  scrape-any example.com --wayback-list --from 2010 -F csv every saved version of a page
  scrape-any oldsite.com --wayback-urls -F csv -o urls.csv every archived URL of a dead site
  scrape-any oldsite.com --wayback 2018 --crawl -F llms -o pack/   rebuild a deleted site as Markdown
  scrape-any --maps "dentists in Lahore" --maps-max 50 --maps-emails -F csv -o dentists.csv
  scrape-any --maps "cafes in Berlin" "bakeries in Berlin" -F jsonl -o berlin.jsonl
  scrape-any --licenses chicago --since 7d --license-type restaurant -F csv -o new.csv
  scrape-any --licenses chicago,nyc --since 3d --licenses-enrich -F csv -o hot.csv   flags no-website
  scrape-any --licenses chicago --since 2d --new-only -F csv -o "new-$(date +%F).csv"   daily cron
  scrape-any --licenses list                               every supported city
  scrape-any --config job.json                             same options, from a JSON file

selectors: CSS (h1, .price, a::attr(href), h1::text), XPath (//h1/text()),
           and a regex filter suffix: ".price|re:[\\d.]+"
modes:     auto (default) tries fast HTTP, then a stealth browser if blocked or empty;
           http never opens a browser; browser always uses the stealth browser.
"""


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="scrape-any",
        description="Scrape any website: fast HTTP with automatic stealth-browser fallback, structured "
        "extraction, pagination, crawling, sitemaps, contacts, and JSON/CSV/Markdown/llms.txt output.",
        epilog=EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("urls", nargs="*", help="one or more URLs (https:// is added when missing)")
    ap.add_argument("-f", "--file", help="file with one URL per line (# comments allowed)")
    ap.add_argument(
        "--config", help='JSON file with any of these options, e.g. {"item": ".card", "field": ["name=h2"]}'
    )
    ap.add_argument("-V", "--version", action="version", version=f"scrape-any {__version__}")

    g = ap.add_argument_group("output")
    g.add_argument("-F", "--format", choices=output.FORMATS, default="json")
    g.add_argument(
        "-o", "--out", help="output file; a path ending in / writes one file per page (or the llms pack)"
    )
    g.add_argument(
        "--report", help="also write the run report (counts, failures, field fill rate) to this JSON file"
    )
    g.add_argument("-q", "--quiet", action="store_true", help="only print warnings and the final summary")
    g.add_argument("-v", "--verbose", action="store_true", help="debug logging, including Scrapling's own")

    g = ap.add_argument_group("extraction")
    g.add_argument("--item", help="selector for each repeated record (product card, table row, listing)")
    g.add_argument(
        "--field",
        action="append",
        default=[],
        metavar="NAME=SELECTOR",
        help="a field inside each --item (repeatable)",
    )
    g.add_argument("--select", help="return every match of this selector, one row each")
    g.add_argument(
        "--contacts",
        action="store_true",
        help="one row per site: emails, phones, socials (checks contact/about pages)",
    )
    g.add_argument(
        "--markdown",
        action="store_true",
        help="add the main content as Markdown to page rows (implied by -F md / llms)",
    )

    g = ap.add_argument_group("navigation")
    g.add_argument("--next", dest="next_sel", help="selector of the next-page link (pagination)")
    g.add_argument("--crawl", action="store_true", help="follow links on the same site")
    g.add_argument("--sitemap", action="store_true", help="start from every URL in the site's sitemaps")
    g.add_argument("--depth", type=int, default=3, help="max link depth for --crawl (default 3)")
    g.add_argument(
        "--max-pages",
        type=int,
        default=20,
        help="page limit for --crawl/--sitemap, per start URL for --next (default 20)",
    )
    g.add_argument("--include", help="regex: only keep pages whose URL matches")
    g.add_argument("--exclude", help="regex: never visit URLs that match")

    g = ap.add_argument_group("fetching")
    g.add_argument("--mode", choices=["auto", "http", "browser"], default="auto")
    g.add_argument("--timeout", type=int, default=30, help="seconds per request (default 30)")
    g.add_argument("--retries", type=int, default=2, help="HTTP retries per URL (default 2)")
    g.add_argument(
        "--proxy",
        action="append",
        default=[],
        help="proxy URL; repeat to rotate (http://user:pass@host:port)",
    )
    g.add_argument("--proxy-file", help="file with one proxy per line, rotated per request")
    g.add_argument(
        "-H",
        "--header",
        action="append",
        default=[],
        metavar="'Name: value'",
        help="extra request header (repeatable)",
    )
    g.add_argument(
        "--cookie", action="append", default=[], metavar="name=value", help="cookie to send (repeatable)"
    )
    g.add_argument(
        "--cloudflare", action="store_true", help="solve Cloudflare challenges from the start (browser)"
    )
    g.add_argument("--wait", dest="wait_selector", help="browser: wait until this CSS selector appears")
    g.add_argument("--wait-ms", type=int, default=0, help="browser: extra wait after load, in ms")
    g.add_argument("--scroll", type=int, default=0, help="browser: scroll N times (infinite-scroll pages)")
    g.add_argument("--show-browser", action="store_true", help="browser: run visibly (debugging)")
    g.add_argument(
        "--block-resources", action="store_true", help="browser: skip images/fonts/media for speed"
    )
    g.add_argument(
        "--capture-api",
        action="store_true",
        help="browser: record the JSON the page loads in the background (XHR/fetch) into the row's 'api' field",
    )
    g.add_argument("--api-filter", help="regex: keep only captured API calls whose URL matches")
    g.add_argument("--screenshot", metavar="DIR", help="browser: save a full-page PNG of every page into DIR")
    g.add_argument(
        "--profile",
        metavar="DIR",
        help="browser: persistent profile; log in once with --show-browser, then reuse the session",
    )
    g.add_argument(
        "--real-chrome",
        action="store_true",
        help="browser: use your installed Google Chrome instead of bundled Chromium",
    )
    g.add_argument("--locale", help="browser: locale such as en-US or de-DE")

    g = ap.add_argument_group("web archives (Wayback Machine / archive.today)")
    g.add_argument(
        "--wayback",
        nargs="?",
        const="latest",
        metavar="WHEN",
        help="read the archived copy instead of the live site: latest (default), earliest, YYYY, YYYY-MM-DD, "
        "or YYYYMMDDhhmmss. Works with every other option, including --crawl and --item",
    )
    g.add_argument(
        "--archive-today",
        action="store_true",
        help="read archived copies from archive.today (best effort, browser)",
    )
    g.add_argument(
        "--wayback-list",
        action="store_true",
        help="list every snapshot of each URL (one row per changed capture)",
    )
    g.add_argument(
        "--wayback-urls", action="store_true", help="list every URL the Wayback Machine holds for each domain"
    )
    g.add_argument(
        "--from", dest="date_from", metavar="DATE", help="archive lists: from this date (YYYY[MMDD])"
    )
    g.add_argument("--to", dest="date_to", metavar="DATE", help="archive lists: up to this date (YYYY[MMDD])")

    g = ap.add_argument_group("Google Maps")
    g.add_argument(
        "--maps",
        action="store_true",
        help='treat the inputs as Maps searches ("dentists in Lahore") or Maps URLs; one row per business',
    )
    g.add_argument("--maps-max", type=int, default=20, help="places per search (default 20)")
    g.add_argument("--maps-lang", default="en", help="Maps language code (default en)")
    g.add_argument(
        "--maps-emails",
        action="store_true",
        help="also visit each business website for emails and social profiles",
    )

    g = ap.add_argument_group("business-licence leads (city open data)")
    g.add_argument(
        "--licenses",
        metavar="CITY",
        action="append",
        default=[],
        help="new businesses from a city's licence feed (repeatable, or comma-separated). "
        "'list' shows the cities. Also any Socrata 'domain/dataset-id' with --date-field",
    )
    g.add_argument(
        "--since", default="7d", help="licences issued since: 7d (default), 2w, 1m, 24h or YYYY-MM-DD"
    )
    g.add_argument(
        "--license-type",
        action="append",
        default=[],
        metavar="KEYWORD",
        help="only these kinds of business, e.g. restaurant, salon, contractor (repeatable)",
    )
    g.add_argument("--date-field", help="custom Socrata source: the column holding the licence date")
    g.add_argument(
        "--date-format", choices=["iso", "yyyymmdd"], default="iso", help="custom source date column format"
    )
    g.add_argument(
        "--licenses-enrich",
        action="store_true",
        help="look each business up on Google Maps; adds lead_status: not_on_google | no_website | has_website, plus phone, website, rating",
    )

    g = ap.add_argument_group("daily runs")
    g.add_argument(
        "--new-only",
        action="store_true",
        help="output only rows that no earlier run of this same job delivered (first run outputs all)",
    )
    g.add_argument(
        "--state",
        metavar="FILE",
        help="where --new-only remembers delivered rows (default: ~/.scrape-any/state/<job>.json)",
    )
    g.add_argument("--reset-state", action="store_true", help="forget what this job delivered, then run")

    g = ap.add_argument_group("limits and politeness")
    g.add_argument("--max-items", type=int, help="hard cap on rows written; the run stops when reached")
    g.add_argument("--dedupe", default="auto", help="dedupe by this field, 'auto' (default), or 'none'")
    g.add_argument(
        "--delay",
        type=float,
        default=1.0,
        help="seconds between requests (default 1; robots.txt Crawl-delay wins if larger)",
    )
    g.add_argument(
        "--ignore-robots",
        action="store_true",
        help="do not check robots.txt (only with the site owner's permission)",
    )
    return ap


def _apply_config(args: argparse.Namespace, ap: argparse.ArgumentParser) -> None:
    if not args.config:
        return
    data = json.loads(Path(args.config).read_text())
    defaults = vars(ap.parse_args([]))
    for key, val in data.items():
        dest = key.replace("-", "_")
        dest = {"next": "next_sel", "wait": "wait_selector"}.get(dest, dest)
        if dest not in defaults:
            ap.error(f"unknown option in {args.config}: {key}")
        current = getattr(args, dest)
        if isinstance(defaults[dest], list):
            setattr(args, dest, (val if isinstance(val, list) else [val]) + current)
        elif current == defaults[dest]:  # the command line wins over the config file
            setattr(args, dest, val)


def job_from_args(args: argparse.Namespace, ap: argparse.ArgumentParser) -> Job:
    urls = list(args.urls)
    if args.file:
        urls += [
            ln.strip()
            for ln in Path(args.file).read_text().splitlines()
            if ln.strip() and not ln.lstrip().startswith("#")
        ]
    proxies = list(args.proxy)
    if args.proxy_file:
        proxies += [
            ln.strip()
            for ln in Path(args.proxy_file).read_text().splitlines()
            if ln.strip() and not ln.startswith("#")
        ]
    headers = {}
    for h in args.header:
        if ":" not in h:
            ap.error(f"header must look like 'Name: value', got {h!r}")
        k, v = h.split(":", 1)
        headers[k.strip()] = v.strip()
    cookies = {}
    for c in args.cookie:
        if "=" not in c:
            ap.error(f"cookie must look like name=value, got {c!r}")
        k, v = c.split("=", 1)
        cookies[k.strip()] = v.strip()
    fields = []
    for f in args.field:
        if "=" not in f:
            ap.error(f"--field must look like name=selector, got {f!r}")
        k, v = f.split("=", 1)
        fields.append((k.strip(), v.strip()))
    job = Job(
        urls=urls,
        fetch=FetchOptions(
            mode=args.mode,
            timeout=args.timeout,
            retries=args.retries,
            proxies=proxies,
            headers=headers,
            cookies=cookies,
            cloudflare=args.cloudflare,
            wait_selector=args.wait_selector,
            wait_ms=args.wait_ms,
            scroll=args.scroll,
            show_browser=args.show_browser,
            block_resources=args.block_resources,
            capture_api=args.capture_api,
            api_filter=args.api_filter,
            screenshot_dir=args.screenshot,
            profile_dir=args.profile,
            real_chrome=args.real_chrome,
            locale=args.locale,
        ),
        select=args.select,
        item=args.item,
        fields=fields,
        markdown=args.markdown or args.format in ("md", "llms"),
        contacts=args.contacts,
        next_sel=args.next_sel,
        crawl=args.crawl,
        sitemap=args.sitemap,
        max_depth=args.depth,
        max_pages=args.max_pages,
        include=args.include,
        exclude=args.exclude,
        max_items=args.max_items,
        dedupe=None if str(args.dedupe).lower() == "none" else args.dedupe,
        delay=args.delay,
        respect_robots=not args.ignore_robots,
        wayback=args.wayback,
        archive_today=args.archive_today,
        wayback_list=args.wayback_list,
        wayback_urls=args.wayback_urls,
        date_from=args.date_from,
        date_to=args.date_to,
        maps=args.maps,
        maps_max=args.maps_max,
        maps_lang=args.maps_lang,
        maps_emails=args.maps_emails,
        licenses=[c.strip() for arg in args.licenses for c in arg.split(",") if c.strip()],
        since=args.since,
        license_types=args.license_type,
        date_field=args.date_field,
        date_format=args.date_format,
        licenses_enrich=args.licenses_enrich,
        new_only=args.new_only or args.reset_state,
        state_path=args.state,
    )
    if job.licenses and (args.urls or args.file or args.item or args.select or args.crawl or args.maps):
        ap.error(
            "--licenses reads city open data; it takes no URLs and cannot be combined with --item/--crawl/--maps"
        )
    if job.licenses and args.format == "llms":
        ap.error("-F llms needs whole pages; use -F csv/json/jsonl with --licenses")
    if args.maps and (
        args.item or args.select or args.crawl or args.wayback or args.wayback_list or args.wayback_urls
    ):
        ap.error("--maps returns business rows; it cannot be combined with --item/--select/--crawl/--wayback")
    if args.maps and args.format == "llms":
        ap.error("-F llms needs whole pages; use -F csv/json/jsonl with --maps")
    if (args.wayback_list or args.wayback_urls) and (args.item or args.select or args.contacts or args.crawl):
        ap.error("--wayback-list/--wayback-urls return archive listings; use --wayback WHEN to extract pages")
    if args.format == "llms" and (job.item or job.select or job.contacts):
        ap.error("-F llms needs whole pages; drop --item/--select/--contacts")
    try:
        job.validate()
    except Exception as e:
        ap.error(str(e))
    return job


def setup_logging(quiet: bool, verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.WARNING if quiet else logging.INFO
    logging.basicConfig(level=level, format="[scrape-any] %(message)s", stream=sys.stderr)
    quiet_scrapling(logging.DEBUG if verbose else logging.CRITICAL)  # failures go to our own report
    for noisy in ("asyncio", "urllib3", "httpx"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def main(argv: list[str] | None = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    if any(c.strip().lower() == "list" for a in args.licenses for c in a.split(",")):
        from .licenses import presets_table

        print(presets_table())
        return 0
    _apply_config(args, ap)
    setup_logging(args.quiet, args.verbose)
    job = job_from_args(args, ap)
    log = logging.getLogger("scrape_any")

    if args.reset_state:
        from .state import default_path

        p = Path(args.state).expanduser() if args.state else default_path(job)
        if p.exists():
            p.unlink()
            log.info("forgot %s", p)
    runner = Runner(job)
    rows: list[dict] = []
    stream = None
    if args.format == "jsonl":
        stream = open(args.out, "w", encoding="utf-8") if args.out else sys.stdout
    try:
        for row in runner.run():
            if stream:
                stream.write(json.dumps(output.public(row), ensure_ascii=False) + "\n")
                stream.flush()
            else:
                rows.append(row)
    except KeyboardInterrupt:
        log.warning("interrupted, writing what was collected so far")
    finally:
        if stream and stream is not sys.stdout:
            stream.close()

    written = []
    if args.format != "jsonl":
        written = output.write(rows, args.format, args.out)
    if runner.store is not None:  # only now, after the rows were written, do they count as delivered
        runner.store.save()
    rep = runner.report
    if args.report:
        Path(args.report).write_text(json.dumps(rep.as_dict(), indent=2) + "\n")
    where = f" -> {args.out}" if args.out else ""
    if len(written) > 1:
        where = f" -> {len(written)} files in {Path(written[0]).parent}/"
    print(f"[scrape-any] done: {rep.summary()}{where}", file=sys.stderr)
    if runner.store is not None:
        print(f"[scrape-any] new-only memory: {rep.state_file}", file=sys.stderr)
    if rep.pages_ok == 0:
        return 1
    return 0 if not (rep.pages_failed or rep.blocked) else 3


if __name__ == "__main__":
    sys.exit(main())
