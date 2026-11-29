# Changelog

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
