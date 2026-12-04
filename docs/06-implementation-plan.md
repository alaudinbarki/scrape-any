# 06 — Implementation Plan

Status: FILLED 2026-11-29. What exists at v0.1.0, how it was verified, and what comes next.

## 0. Distribution (2026-12-02)

- **Claude Code plugin:** `.claude-plugin/plugin.json` + `.claude-plugin/marketplace.json` (marketplace
  `alaudinbarki-tools`, plugin source `./`, the skill in `skills/scrape-any/` is discovered automatically).
  `claude plugin validate .` passes; a local `marketplace add` + `install` loaded `Skills (1) scrape-any`
  (checked 2026-12-02, then removed). Users: `/plugin install scrape-any --marketplace alaudinbarki/scrape-any`.
- **Listings:** Agensi (free, live), SkillHQ (free, published), MCP Marketplace ("Scrape Any MCP Server",
  free, submitted 2026-12-02, pending review). Not on MCPize: it needs a local browser per install.

## 1. Done (v0.1.0, 2026-11-29)

| Item | Verified by |
|---|---|
| CLI, Python API, MCP server (9 tools) | `pytest -q` 33/33; MCP tools called in-process (`scrape_page`, `extract_items`, `wayback_page`) |
| Auto HTTP → browser → Cloudflare solver | live: `quotes.toscrape.com/js/` (10 rows), `scrapingcourse.com/cloudflare-challenge` (passed) |
| Items, regex/XPath selectors, pagination, dedupe, cap | tests `test_items_pagination_and_dedupe`, `test_max_items_cap`; live `examples/job-quotes.json` (30 rows) |
| Crawl, robots.txt, sitemap index + .gz | tests `test_crawl_*`, `test_sitemap_index_gz` |
| Contacts | test `test_contacts_merges_contact_page` |
| API capture, screenshots | live: 3 XHR calls captured on `/scroll`; 2.0 MB full-page PNG of books.toscrape.com |
| Wayback page / list / URLs | live: example.com 2002, 2005 and 2015 copies; 14 captures 2010–2013 |
| Docs, CI workflow, Dockerfile, MIT license | commit 9d3ebb3 |
| v0.4.1 enrichment correctness fix (address match, unreadable ≠ not_on_google, redirect wait) | 3 live cases correct; tests 54/54 |
| v0.4.0 `--new-only` daily runs + daily script + launchd plist | live: Chicago twice → 103 then 0; daily script: 22 rows, rerun 0, two new keys appended (24 rows, one header); tests 49/49 |
| v0.3.0 business-licence leads + `business_licenses` MCP tool | live: 10 city presets return rows; Chicago food + enrich: 5 not_on_google, 1 has_website; tests 42/42 |
| v0.2.0 Google Maps mode + `google_maps` MCP tool | live: 8 cafés Islamabad in 40 s; 4 Lahore dentists with emails for 3; tests 36/36 |

## 2. Not done or not verified

- CI has not run: GitHub refused to start jobs on 2026-11-29 ("account is locked due to a billing issue"). Docker image not built yet.
- archive.today path: not reachable from the author's network on 2026-11-29; untested.
- `--profile` login reuse and `--real-chrome`: wired to Scrapling options, not exercised live yet.
- The package name `scrape-any` was free on PyPI on 2026-11-29 (HTTP 404 on `/pypi/scrape-any/json`); not published.
- Still not on PyPI on 2026-12-04, so README, LAUNCHGUIDE.md, `llms-install.md` and the MCP server's missing-extra
  message point to the GitHub install pinned to `v0.4.1` (verified 2026-12-03 in a clean venv: installs, MCP server
  starts, 11 tools). Switch them back to plain `pip install "scrape-any[mcp]"` once step 2 below is done.

## 3. Next (ordered)

0. Licences: more cities (Austin, Dallas, Denver use non-Socrata portals).
0. Google Maps: grid search for whole-city coverage (one search returns ~120 places max); reviews text.
1. Push to GitHub; confirm CI is green on 3.12 / 3.13.
2. Publish to PyPI (`uv build && uv publish`) after CI passes.
3. Optional concurrency (`--concurrency N`, per-host limit 1) for multi-host URL lists.
4. Change watch: compare a page with its last Wayback capture or a previous run (`--diff`).
5. Browser path in CI: a job that runs `scrapling install` and a marked `network` test set.
6. Template recipes for common site types (`examples/`), contributed as `--config` files.

## 4. Release checklist

`pytest -q` · `ruff check` · `ruff format --check` · update `CHANGELOG.md` and the version in
`pyproject.toml` and `__init__.py` · `docker build` · tag `vX.Y.Z`.
