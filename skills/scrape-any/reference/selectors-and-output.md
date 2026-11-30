# Selectors and output fields

## Selectors (`--item`, `--field`, `--select`, `--next`)

| Form | Example | Returns |
|---|---|---|
| CSS element | `h2`, `.price`, `div.card > a` | the element's visible text |
| CSS text node | `h1::text` | the text node only |
| CSS attribute | `a::attr(href)`, `img::attr(src)` | the attribute; links become absolute when the field name contains url, link, href, image, img, src, logo, photo or thumbnail |
| XPath | `//h2/text()`, `xpath://span[@class='p']` | the XPath result |
| Regex filter | `.price|re:[\d.,]+`, `.sku|re:SKU-(\d+)` | first regex match, or group 1 |

## Page record (`scrape-any URL`, JSON)

`url, status, title, description, canonical, language, h1[], h2[], og_image, emails[], phones[],
socials{linkedin|twitter|facebook|instagram|youtube|tiktok|github|...: [urls]}, links[], images[],
tables[[[cells]]], jsonld[], text, word_count, fetched_via (http|browser)` plus `markdown` with
`-F md`, `api[]` with `--capture-api`, `screenshot` with `--screenshot`, and `snapshot_url`,
`snapshot_time` with `--wayback`.

## Rows

- `--item` rows: `source_url` then the fields in the order given.
- `--contacts` rows: `source_url, site, title, emails[], phones[], socials{}, pages_checked[]`.
- `--wayback-list` rows: `url, snapshot_time, timestamp, status, mimetype, digest, length, snapshot_url, raw_url`.
- `--wayback-urls` rows: `url, first_seen, status, mimetype, length, raw_url`.

## Formats (`-F`)

`json` (default; one object for one page) · `jsonl` (streamed, best for big crawls) · `csv` (lists
joined with `; `, heavy fields become counts) · `md` (`-o dir/` = one file per page) · `text` · `llms`
(`llms.txt` + `llms-full.txt`).

## Summary line and report

Every run ends with `[scrape-any] done: …` on stderr: pages ok/failed/blocked, rows, duplicates dropped,
fields that were empty and how often. `--report run.json` saves the full report (failures with
reasons, field fill rates, HTTP vs browser counts).
