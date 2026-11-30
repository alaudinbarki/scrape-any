# 05 — Backend Schema Doc

Status: FILLED 2026-11-29. There is no database or server state. The "schema" is the in-memory
configuration objects and the output row shapes, read from `crawler.py`, `fetcher.py`, `extract.py`
and `archive.py`.

## 1. Configuration

`FetchOptions` (`fetcher.py`): `mode` (auto|http|browser), `timeout` s, `retries`, `proxies[]`,
`headers{}`, `cookies{}`, `cloudflare`, `wait_selector`, `wait_ms`, `scroll`, `show_browser`,
`block_resources`, `capture_api`, `api_filter`, `screenshot_dir`, `profile_dir`, `real_chrome`, `locale`.

`Job` (`crawler.py`): `urls[]`, `fetch`, `select`, `item`, `fields[(name, selector)]`, `markdown`,
`contacts`, `next_sel`, `crawl`, `sitemap`, `max_depth`=3, `max_pages`=20, `include`, `exclude`,
`max_items`, `dedupe`="auto", `delay`=1.0, `respect_robots`=True, `wayback`, `archive_today`,
`wayback_list`, `wayback_urls`, `date_from`, `date_to`.

## 2. Row kinds (internal `_kind`, stripped on output)

| `_kind` | Produced by | Fields |
|---|---|---|
| `page` | full page record | `url, status, title, description, canonical, language, h1[], h2[], og_image, emails[], phones[], socials{name: [url]}, links[], images[], tables[[[cell]]], jsonld[], text, word_count, fetched_via` (+ `markdown`, `api[{url, method, status, data}]`, `screenshot`, `snapshot_url`, `snapshot_time`) |
| `item` | `--item` / `--select` | `source_url`, user fields, or `match` (+ `snapshot_*` in archive mode) |
| `contacts` | `--contacts` | `source_url, site, title, emails[], phones[], socials{}, pages_checked[]` |
| `license` | `--licenses` | `source_url` (dataset), `name, legal_name, category, address, city, state, zip, country, phone, start_date, license_id, latitude, longitude, source, dataset_url` (+ `lead_status, maps_name, website, rating, reviews_count, maps_url, maps_match, google_note` with `--licenses-enrich`) |
| `maps` | `--maps` | `source_url` (the search phrase), `name, category, categories[], address, phone, website, rating, reviews_count, price_range, status, description, hours{day: text}, latitude, longitude, plus_code, timezone, place_id, data_id, thumbnail, reviews_url, maps_url` (+ `emails[]`, `socials{}` with `--maps-emails`) |
| `archive` | `--wayback-list` | `source_url, url, snapshot_time, timestamp, status, mimetype, digest, length, snapshot_url, raw_url` |
| `archive` | `--wayback-urls` | `source_url, url, first_seen, status, mimetype, length, raw_url` |

## 3. Dedupe keys (`Collector._key`)

`dedupe="auto"`: page rows by `url`; maps rows by `place_id`; licence rows by source + name + address; other rows by all their fields except `source_url`.
A named field dedupes by that field; `none` turns dedupe off.

## 4. `--new-only` state file (`state.py`)

`~/.scrape-any/state/<first-input>-<hash>.json`: `{"version": 1, "job": {urls, licenses, license_types,
maps, item, fields, select, contacts, crawl, sitemap, wayback, wayback_list, wayback_urls}, "updated": ISO
time, "count": n, "seen": {sha1(identity)[:20]: "YYYY-MM-DD first seen"}}`. Identity per row kind is
`Collector.identity`. Entries older than 180 days are dropped on save.

## 4b. Run report (`Report.as_dict`, `--report`)

`pages_ok, pages_failed, blocked, robots_skipped, rows, duplicates, cap_hit, already_seen, first_run, state_file, empty_fields{field: n},
field_fill_rate{field: 0..1}, failures[{url, error, via?}], fetch_stats{http, browser, escalations,
errors}, seconds`.

## 5. External APIs used

| API | Call | Module |
|---|---|---|
| Wayback CDX | `GET web.archive.org/cdx/search/cdx?url=…&output=json&fl=timestamp,original,statuscode,mimetype,digest,length` (+ `collapse=digest` or `urlkey`, `matchType=domain`, `from`, `to`, `filter`) | `archive.snapshots`, `archive.site_urls` |
| Wayback raw snapshot | `GET web.archive.org/web/<ts>id_/<url>` (redirects to the closest capture) | `archive.snapshot_url` |
| archive.today | `GET archive.ph/newest/<url>` or `/oldest/<url>` | `archive.archive_today_url` |
| Socrata open data | `GET https://<domain>/resource/<id>.json?$where=…&$order=<date> DESC&$limit=1000&$offset=…` | `licenses.fetch` |
| Google Maps | `GET google.com/maps/search/<query>?hl=<lang>` then each `/maps/place/...` in the browser; data read from `window.APP_INITIALIZATION_STATE[3][*][6 or 5]` | `maps.py` |
| robots.txt / sitemaps | `GET <site>/robots.txt`, `Sitemap:` lines, `/sitemap.xml`, `/sitemap_index.xml`, `.gz` | `discover.py` |
