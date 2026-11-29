# 03 — App Flow Doc

Status: FILLED 2026-11-29 from `cli.py`, `crawler.py` and `fetcher.py`.

## 1. Entry points

| Entry | File | Leads to |
|---|---|---|
| `scrape-any …` | `cli.main` | parse → `_apply_config` → `job_from_args` → `Runner.run()` → `output.write` |
| `scrape_any.scrape(...)` | `__init__.scrape` | builds `Job` + `FetchOptions` → `crawler.run` → rows (+ `Report`) |
| `scrape-any-mcp` | `mcp_server.main` | MCP tool → `Job` → `crawler.run` in a worker thread → text/JSON/Image |

## 2. Main flow (one run)

```
URLs (+ -f file, + --config)
  │
  ├─ --wayback-list / --wayback-urls ──► archive.snapshots / archive.site_urls (CDX) ──► rows
  ├─ (--new-only: Runner loads ~/.scrape-any/state/<job>.json; Collector drops rows delivered before;
  │                 cli saves new keys after the output file is written)
  ├─ --licenses ──► per city: Socrata SoQL pages (since..now, type keywords) → normalise → rows
  │                 (+ --licenses-enrich: Maps search "name, street, city" → place → name match ≥ 0.5 → lead_status)
  ├─ --maps ──► per phrase: Maps search (scroll feed) → each place: read state JSON → row
  │              (+ --maps-emails: contacts crawl of the business website, max 3 subpages)
  ├─ --contacts ──► per site: home + up to 5 contact/about/team pages ──► one merged row
  └─ normal ──► queue (start URLs, + sitemap URLs if --sitemap)
                  │  for each URL until max_pages / max_items:
                  ├─ robots.txt allowed?  (skip and count if not; off in archive mode)
                  ├─ polite wait (delay or Crawl-delay)
                  ├─ Fetcher.fetch(mapped URL)        ← --wayback maps to web.archive.org/web/<ts>id_/<url>
                  │     HTTP → [blocked? JS shell? selector missed?] → browser → [Cloudflare?] → solver
                  ├─ still blocked / HTTP ≥ 400 → Report.failures, next URL
                  ├─ extract: --item rows | --select matches | full page record (+ markdown, api, screenshot)
                  ├─ Collector.add: dedupe, hard cap, field fill counts
                  ├─ --next: push next-page link to the front of the queue
                  └─ --crawl: push same-host links (minus files and --exclude) up to --depth
  │
  └─ write: json | jsonl (streamed during the run) | csv | md | text | llms → summary line (+ --report)
```

## 3. Mode switch decisions (`Fetcher.fetch`)

| Condition | Result |
|---|---|
| `--mode http` | HTTP only; exceptions propagate to the runner as failures |
| `--mode browser`, or `--capture-api` / `--screenshot` / `--profile` | browser only |
| auto + HTTP status 401/403/407/429/503 or a strong bot marker | browser |
| auto + < 250 chars of text and ≥ 2 scripts or an SPA marker | browser |
| auto + `--item`/`--select` matched nothing | browser |
| browser result still shows a Cloudflare marker and `--cloudflare` was off | browser again with `solve_cloudflare=True` |

## 4. Exit and error states

| State | What the user sees | Exit code |
|---|---|---|
| everything ok | `done: N page(s) ok, M row(s)…` | 0 |
| some pages failed or were blocked | warnings per URL + summary with counts | 3 |
| nothing could be read | summary with `0 page(s) ok` | 1 |
| bad options | argparse error message | 2 |
| Ctrl-C | "interrupted, writing what was collected so far", then normal output | as above |

## 5. MCP tool flow

Each tool builds a `Job` with fixed, safe defaults (robots on, short delays, bounded `max_chars`), runs
it in a thread, prefixes the result with the untrusted-data notice, and truncates long text with a
`[truncated, N more characters]` marker. `screenshot` returns an MCP `Image`.
