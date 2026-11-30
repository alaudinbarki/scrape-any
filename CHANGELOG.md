# Changelog

## 0.4.1 — 2026-11-30

- **Fix: `--licenses-enrich` could report wrong `lead_status`.** (1) A chain's other branch with the same
  name was accepted as the new business (measured: "Pazza Pizza, 2037 W Roscoe St" matched the Taylor St
  branch and reported its website). A place now also needs the same street number. (2) A Google page that
  could not be read was reported as `not_on_google`; it is now `lookup_failed`. (3) One-result searches
  redirect to the place page ~2 s after the heading renders; the search now waits for a definite answer.
- New column `google_note` explains each decision ("same name at … (another location)", "Google returned
  no results", "Google page could not be read …").
- Up to 3 Google results are checked per licence instead of 1.

## 0.4.0 — 2026-11-29

- **`--new-only`** for daily runs: outputs only rows no earlier run of the same job delivered (first run
  outputs all). Works in every mode; identity = licence city+name+address, Maps place ID, page URL, item
  fields, contacts site. Memory in `~/.scrape-any/state/<job>.json` (`--state FILE`, `--reset-state`,
  `SCRAPE_ANY_STATE_DIR`), keys expire after 180 days, written atomically and only after the output was
  written, so a failed run never marks leads as delivered. Already-delivered licences and Maps places
  skip the slow Maps/website enrichment. The job identity ignores `--since` and limits, so a daily
  `--since 3d` overlaps safely.
- `examples/daily-leads.sh` (one CSV per day, later runs append, empty days leave no file) and
  `examples/com.scrape-any.daily-leads.plist` (macOS launchd, 06:00 daily); cron line in the README.
- MCP `business_licenses(new_only=True)`.

## 0.3.0 — 2026-11-29

- **New-business leads from city licence open data** (`--licenses chicago --since 7d`): 10 verified city
  feeds (Chicago, NYC, Los Angeles, San Francisco, Seattle, New Orleans, Norfolk, Everett, Calgary,
  Edmonton) plus any Socrata `domain/dataset-id`; one normalised row shape; `--license-type` keyword
  filters pushed to the API; future-dated typos filtered out; paging; `--licenses list`.
- `--licenses-enrich`: Google Maps lookup per business with a name-match guard and `lead_status`
  (`not_on_google`, `no_website`, `has_website`, `lookup_failed`).
- MCP tool `business_licenses` (11 tools). `scrape(None, licenses=[...])` in Python.
- HTTP uses certifi's CA bundle: curl_cffi's built-in list lacks GlobalSign Root R46 and failed TLS on
  data.cityofchicago.org (verification stays on).

## 0.2.0 — 2026-11-29

- **Google Maps mode** (`--maps "dentists in Lahore"`): one row per business with name, categories,
  address, phone, website, rating, review count, hours, coordinates, plus code and place ID; `--maps-emails`
  reads each business website for emails and social profiles; places deduped by place ID. Field positions
  ported from gosom/google-maps-scraper (MIT).
- MCP tool `google_maps` (10 tools in total).
- Scrapling's own log lines are silenced unless `-v`; failures stay in the run report.
- Requires Python 3.12+ (3.10 is end-of-life; the fixed soupsieve release needs 3.11.5+). Lock upgraded off soupsieve 2.10 (GHSA-6655-6qjp-jx7x, GHSA-mmhr-3c5m-f64f).

## 0.1.0 — 2026-11-29

First release.

- `scrape-any` CLI, `scrape()` Python API and `scrape-any-mcp` MCP server (9 tools).
- Auto mode: fast HTTP with a Chrome TLS fingerprint, then an automatic switch to a stealth browser on
  bot walls, JavaScript shells, or selectors that matched nothing; then the Cloudflare solver.
- Extraction: full page records (meta, headings, text, links, images, tables, JSON-LD, emails, phones,
  socials), repeated items with CSS / XPath / regex selectors, main-content Markdown.
- Navigation: pagination, same-site crawling, sitemap discovery (indexes and .gz), include/exclude.
- Browser features: API capture (XHR/fetch JSON), full-page screenshots, persistent login profiles,
  scrolling, wait-for-selector, real Chrome, proxies with rotation.
- Web archives: `--wayback WHEN`, `--wayback-list`, `--wayback-urls`, best-effort `--archive-today`.
- Reliability: hard `--max-items` cap, dedupe, run report with field fill rates, robots.txt and
  Crawl-delay honoured by default.
- Output: json, jsonl (streamed), csv, md, text, llms (`llms.txt` + `llms-full.txt`).
