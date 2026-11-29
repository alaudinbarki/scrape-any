# Changelog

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
