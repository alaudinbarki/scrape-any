# 02 — Technical Requirement Doc (TRD)

Status: FILLED 2026-11-29 from `pyproject.toml`, `src/scrape_any/*.py` and the installed environment.

## 1. Stack (measured 2026-11-29 in `.venv`, `importlib.metadata`)

| Part | Choice | Version |
|---|---|---|
| Language | Python | ≥ 3.12 (dev venv: 3.13); 3.10 dropped in 0.2.0: EOL, and fixed soupsieve needs ≥ 3.11.5 |
| Fetch engine | Scrapling (`Fetcher`, `StealthySession`) | 0.5.1 |
| HTTP impersonation | curl_cffi (via Scrapling) | 0.17.0 |
| Browser | Patchright Chromium (via Scrapling) | 1.64.4 (chromium-1248) |
| Parsing | lxml + cssselect (via Scrapling `Selector`) | lxml 6.2.0 |
| Markdown | markdownify | 1.2.4 |
| Agent interface | MCP Python SDK (optional extra `mcp`) | 2.3.0; 1.x also supported (`mcp_server.py` import fallback) |
| Build | hatchling, `src/` layout | — |
| Lint/test | ruff, pytest | — |

## 2. Modules (`src/scrape_any/`, line counts measured 2026-11-29)

| Module | Lines | Responsibility |
|---|---|---|
| `cli.py` | 354 | argparse CLI, `--config` JSON merge (CLI wins), logging, exit codes |
| `crawler.py` | 432 | `Job`, `Runner` loop, `Collector` (cap + dedupe), `Report`, contacts and archive-list modes |
| `fetcher.py` | 268 | HTTP / browser / auto escalation, proxies, API capture, screenshots, profiles |
| `extract.py` | 261 | selectors (CSS/XPath/regex), page record, items, contacts |
| `mcp_server.py` | 289 | 9 MCP tools, runs the sync engine in a worker thread |
| `state.py` | 96 | `--new-only` memory: job signature, hashed row keys with first-seen date, 180-day expiry, atomic save |
| `licenses.py` | 438 | city licence sources (Socrata), SoQL query builder, column normaliser, name match, unit stripping |
| `maps.py` | 221 | Google Maps search (scroll feed), place record parse from `APP_INITIALIZATION_STATE`, consent wall |
| `archive.py` | 186 | Wayback URLs/dates, CDX snapshot and domain listings, archive.today URLs |
| `output.py` | 152 | json / jsonl / csv / md / text / llms writers |
| `content.py` | 119 | main-content selection (prose score) and Markdown |
| `discover.py` | 103 | robots.txt cache, Crawl-delay, sitemap discovery (index + .gz) |
| `detect.py` | 77 | bot-wall and JS-shell detection |

## 3. Key technical decisions

- **Escalation is per URL, not per run** (`Fetcher.fetch`). HTTP first; browser on block, JS shell,
  HTTP exception, or the caller's `needs()` check (an `--item`/`--select` that matched nothing).
  Browser-only features (`capture_api`, `screenshot_dir`, `profile_dir`) skip HTTP
  (`FetchOptions.browser_required`).
- **One browser per run.** `StealthySession` is created lazily and reused, then closed in `Fetcher.close()`.
- **Bot-wall detection has strong and weak markers** (`detect.py`). Weak ones ("access denied",
  recaptcha) only count when the page has < 1500 chars of text, to avoid false positives on real pages.
- **Main content** = the smallest candidate container holding ≥ 70% of the body's prose score
  (text outside links + 40 per `<p>`). The 306-html-to-markdown Actor's scorer let `<body>` win every
  time; this fixes that.
- **Archive reads use Wayback `id_` mode**, so links stay original. The runner reports the original
  URL (`Runner._final`) and maps every fetch through `Runner._fetch_url`, which makes crawling an
  archived site work unchanged. Robots checks are off in archive mode (the live site is never contacted).
- **Google Maps data comes from the page's JavaScript state, not HTML.** Measured 2026-11-29: the served
  HTML (HTTP and browser) holds only a 2 KB stub; the full place record (~78 KB) exists only in
  `window.APP_INITIALIZATION_STATE` after scripts run. Patchright evaluates in an isolated world by
  default, which cannot see page globals, so `maps.place` calls `page.evaluate(..., isolated_context=False)`.
  Array positions ported from gosom/google-maps-scraper `gmaps/entry.go` (MIT).
- **Licence feeds**: one normaliser with ordered column-name candidates (`licenses.NAME`, `ADDRESS`…)
  instead of a mapping per city, so a custom Socrata dataset usually works without configuration. Filters
  run server-side in SoQL; the upper date bound is "now" because feeds contain future-dated typos
  (Delaware had 2092, LA 2027 on 2026-11-29). Cincinnati was dropped: its recent rows have no business name.
- **`--new-only` ordering** (`crawler.Collector.add`): max-items cap → duplicate within this run → delivered
  by an earlier run → accept. `SeenStore.contains` checks only committed keys, so in-run repeats are counted
  as duplicates, not as "delivered". The store is saved by the caller after output is written
  (`cli.main`, `crawler.run`), never inside the run loop. Licence and Maps paths call
  `Collector.delivered_before` before enrichment to skip the browser for known rows.
- **Licence → Google match** (`Runner._maps_lookup`, 0.4.1): `maps.search_detail` reports `results | single |
  none | unreadable`; only `none`, or readable results with no name+street-number match, give
  `not_on_google`; unreadable pages give `lookup_failed`. Street numbers via `licenses.same_location`.
- **TLS roots**: `Fetcher.http` passes `verify=certifi.where()`. curl_cffi's bundled CA list lacks
  GlobalSign Root R46 (data.cityofchicago.org failed with curl error 60 on 2026-11-29; OpenSSL verified it).
- **Scrapling logging** is forced quiet after import (`fetcher.quiet_scrapling`), because Scrapling
  sets its logger to INFO on first import.
- **MCP**: the sync Playwright API can't run inside the server's event loop, so tools use
  `anyio.to_thread.run_sync`.

## 4. Non-functional requirements

| Need | How it is met |
|---|---|
| Politeness | default `delay=1.0` s; robots.txt `Crawl-delay` wins when larger (cap 30 s) |
| Hard limits | `Collector` never stores more than `max_items` and stops the loop when full |
| Large crawls | `-F jsonl` streams rows as they arrive (`cli.main`) |
| Observability | `Report` (summary line + `--report` JSON); per-page log line with `via=` and the switch reason |
| Offline tests | `tests/conftest.py` serves `tests/fixtures/site` on 127.0.0.1; the browser is stubbed with monkeypatch |

## 5. Known gaps (as built)

- Sequential fetching only; no concurrency option.
- `--cookie` is sent as a `Cookie` header in browser mode (browser cookies need a domain).
- archive.today support is untested from the author's network (archive.ph timed out on 2026-11-29).
- The browser path is covered by live runs (PRD §4), not by CI tests, because CI has no browser installed.
