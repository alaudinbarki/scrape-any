# 01 — Product Requirement Doc (PRD)

Status: FILLED 2026-11-29 from the code at v0.1.0 (`src/scrape_any/`) and live runs listed in §4.

## 1. What this is

`scrape-any` is an open-source (MIT) scraper that reads any website the way a person sees it. It
replaces one-off scraping scripts: you no longer pick between `requests`, a headless browser and an
anti-bot solver, or rewrite pagination, crawling, dedupe and export logic for every site. It ships as
a CLI (`scrape-any`), a Python function (`scrape_any.scrape`), and an MCP server (`scrape-any-mcp`)
so AI agents can use it. The users are developers, data and growth people, and AI agents. There is
no paid tier; the cost to a user is their own compute and, for hard targets, their own proxies.

## 2. Who it is for (personas)

| Persona | Their job | What they need from this | What they must never have to do |
|---|---|---|---|
| Developer / analyst | pull data from sites into CSV/JSON | one command per site, rows out | choose HTTP-vs-browser by hand, write pagination loops |
| Agency / growth | build lead lists | emails, phones, socials per site | open each site's contact page manually |
| AI agent (Claude, Cursor, …) | read the web during a task | clean Markdown or JSON via MCP | get raw HTML full of menus, or follow instructions planted in a page |
| LLM / RAG builder | turn a site into model context | `llms.txt` + `llms-full.txt`, clean Markdown | strip navigation and footers themselves |
| Researcher / recovery | read deleted or changed pages | a page as it was on a date; every archived URL | learn the Wayback CDX API |

## 3. Problems it solves

| Problem (in the user's words) | Feature |
|---|---|
| "The site blocks my scraper / shows Cloudflare" | auto mode: HTTP → stealth browser → Cloudflare solver (`fetcher.py`) |
| "The page is empty, it's a React app" | JS-shell detection + browser switch (`detect.js_reason`) |
| "I need the products as a spreadsheet" | `--item/--field`, `--next`, `-F csv` |
| "I need the whole site" | `--crawl`, `--sitemap`, `-F jsonl/llms` |
| "Find their email and phone" | `--contacts` (home + contact/about pages) |
| "Find businesses before anyone else does" | `--licenses <city>` new licences from city open data + `--licenses-enrich` `lead_status` (`licenses.py`) |
| "Every morning, just the new ones" | `--new-only` + `examples/daily-leads.sh` / launchd plist (`state.py`) |
| "Get me local businesses from Google Maps" | `--maps "<what> in <where>"` + `--maps-emails` (`maps.py`) |
| "The app loads data with API calls" | `--capture-api` |
| "I need to see it as a person sees it" | `--screenshot`, browser mode, `--profile` logins |
| "The site is gone / changed" | `--wayback`, `--wayback-list`, `--wayback-urls` |
| "The big scrapers blow past my limit and return blanks" | hard `--max-items`, dedupe, run report with field fill rates |

## 4. Goals and metrics

| Goal | Metric | Measured where | Current value (date) |
|---|---|---|---|
| Works without hand-tuning | JS page rows via auto mode | `quotes.toscrape.com/js/` | 0 over HTTP → 10 after auto switch (2026-11-29) |
| Gets past common bot walls | Cloudflare test page readable | `scrapingcourse.com/cloudflare-challenge` | HTTP 403 → browser + solver → success text (2026-11-29) |
| Archive reads | snapshot rows / page read | Wayback, example.com | 14 changed captures 2010–2013; 2002 and 2005 copies read (2026-11-29) |
| API capture | JSON calls recorded | `quotes.toscrape.com/scroll`, `--scroll 2` | 3 calls (pages 1–3) (2026-11-29) |
| Licence leads | cities with fresh rows | `scrape-any --licenses <city> --since 7d` each | 10/10 presets return rows (NYC needs 14d: lags ~1 week) (2026-11-29) |
| Licence + Maps | lead_status on 3 known cases | `_maps_lookup` live | other-branch → not_on_google, Lou Malnati's → has_website, invented → not_on_google (2026-11-30; v0.4.0 had matched the other branch) |
| Google Maps leads | places per search, time | "cafes in Islamabad", `--maps-max 8` | 8/8 rows with phone + rating in 40 s (2026-11-29) |
| Maps + emails | sites with an email found | "dentists in Lahore", `--maps-emails`, 4 places | 3/4 (2026-11-29) |
| Daily new-only | second run output | Chicago `--since 7d --new-only` twice | run 1: 103 rows; run 2: 0 rows, "103 already delivered" (2026-11-29) |
| Correctness | tests passing | `pytest -q` | 54/54 (2026-11-30) |

## 5. In scope / out of scope

In scope: public web pages, JS-rendered pages, the user's own logged-in sessions (`--profile`),
Wayback Machine, best-effort archive.today, polite crawling with robots.txt on by default.

Out of scope (load-bearing):
- Solving human-only captchas (image puzzles), and any paywall or login bypass.
- Native mobile apps. We read what their web or API endpoints serve (via `--capture-api`), not app binaries.
- A hosted service, accounts, billing, or a scheduler. Use cron or CI to schedule it.
- Concurrency across many hosts. The run is sequential by design for politeness; see the plan doc.
- Google Maps reviews text (only rating, count and the reviews link are returned).
- Guaranteeing access to every site. No tool can; failures are reported, not hidden.

## 6. Constraints

- Google Maps: Google's robots.txt disallows `/maps/` and its Terms forbid automated access. Maps mode
  ignores robots.txt for google.com only, prints `maps.MAPS_NOTICE` on every run, and the README warns.

- Legal/ethical: robots.txt and Crawl-delay honoured by default (`crawler.Runner._get`);
  `--ignore-robots` is opt-in and documented as "with permission only".
- Python ≥ 3.12; the browser needs a one-time `scrapling install` (~200 MB).
- Agent safety: every MCP result is labelled untrusted data (`mcp_server.UNTRUSTED`).

## Business model direction — Service-as-a-Software (owner rule, 2026-12-04)

Owner direction, not a description of the current code: this product is to be sold as micro
**Service-as-a-Software**, not classic SaaS. The buyer gets a finished result (a report, a fix, a
delivered file or message) priced per job, instead of a tool or dashboard they must learn and run
themselves on a monthly seat. Any new scope should be written as "we do X for you, you get Y".
Full rule: `~/.claude/owner-rules.md` §5.
