# scrape-any command reference

Generated from `scrape-any --help` (v0.4.0). Run that command for the installed version's exact options.

```text
usage: scrape-any [-h] [-f FILE] [--config CONFIG] [-V]
                  [-F {json,jsonl,csv,md,text,llms}] [-o OUT]
                  [--report REPORT] [-q] [-v] [--item ITEM]
                  [--field NAME=SELECTOR] [--select SELECT] [--contacts]
                  [--markdown] [--next NEXT_SEL] [--crawl] [--sitemap]
                  [--depth DEPTH] [--max-pages MAX_PAGES] [--include INCLUDE]
                  [--exclude EXCLUDE] [--mode {auto,http,browser}]
                  [--timeout TIMEOUT] [--retries RETRIES] [--proxy PROXY]
                  [--proxy-file PROXY_FILE] [-H 'Name: value']
                  [--cookie name=value] [--cloudflare] [--wait WAIT_SELECTOR]
                  [--wait-ms WAIT_MS] [--scroll SCROLL] [--show-browser]
                  [--block-resources] [--capture-api]
                  [--api-filter API_FILTER] [--screenshot DIR] [--profile DIR]
                  [--real-chrome] [--locale LOCALE] [--wayback [WHEN]]
                  [--archive-today] [--wayback-list] [--wayback-urls]
                  [--since SINCE] [--license-type KEYWORD]
                  [--date-field DATE_FIELD] [--date-format {iso,yyyymmdd}]
                  [--licenses-enrich] [--new-only] [--state FILE]
                  [--reset-state] [--max-items MAX_ITEMS] [--dedupe DEDUPE]
                  [--delay DELAY] [--ignore-robots]
                  [urls ...]

Scrape any website: fast HTTP with automatic stealth-browser fallback, structured extraction, pagination, crawling, sitemaps, contacts, and JSON/CSV/Markdown/llms.txt output.

positional arguments:
  urls                  one or more URLs (https:// is added when missing)

options:
  -h, --help            show this help message and exit
  -f, --file FILE       file with one URL per line (# comments allowed)
  --config CONFIG       JSON file with any of these options, e.g. {"item":
                        ".card", "field": ["name=h2"]}
  -V, --version         show program's version number and exit

output:
  -F, --format {json,jsonl,csv,md,text,llms}
  -o, --out OUT         output file; a path ending in / writes one file per
                        page (or the llms pack)
  --report REPORT       also write the run report (counts, failures, field
                        fill rate) to this JSON file
  -q, --quiet           only print warnings and the final summary
  -v, --verbose         debug logging, including Scrapling's own

extraction:
  --item ITEM           selector for each repeated record (product card, table
                        row, listing)
  --field NAME=SELECTOR
                        a field inside each --item (repeatable)
  --select SELECT       return every match of this selector, one row each
  --contacts            one row per site: emails, phones, socials (checks
                        contact/about pages)
  --markdown            add the main content as Markdown to page rows (implied
                        by -F md / llms)

navigation:
  --next NEXT_SEL       selector of the next-page link (pagination)
  --crawl               follow links on the same site
  --sitemap             start from every URL in the site's sitemaps
  --depth DEPTH         max link depth for --crawl (default 3)
  --max-pages MAX_PAGES
                        page limit for --crawl/--sitemap, per start URL for
                        --next (default 20)
  --include INCLUDE     regex: only keep pages whose URL matches
  --exclude EXCLUDE     regex: never visit URLs that match

fetching:
  --mode {auto,http,browser}
  --timeout TIMEOUT     seconds per request (default 30)
  --retries RETRIES     HTTP retries per URL (default 2)
  --proxy PROXY         proxy URL; repeat to rotate
                        (http://user:pass@host:port)
  --proxy-file PROXY_FILE
                        file with one proxy per line, rotated per request
  -H, --header 'Name: value'
                        extra request header (repeatable)
  --cookie name=value   cookie to send (repeatable)
  --cloudflare          solve Cloudflare challenges from the start (browser)
  --wait WAIT_SELECTOR  browser: wait until this CSS selector appears
  --wait-ms WAIT_MS     browser: extra wait after load, in ms
  --scroll SCROLL       browser: scroll N times (infinite-scroll pages)
  --show-browser        browser: run visibly (debugging)
  --block-resources     browser: skip images/fonts/media for speed
  --capture-api         browser: record the JSON the page loads in the
                        background (XHR/fetch) into the row's 'api' field
  --api-filter API_FILTER
                        regex: keep only captured API calls whose URL matches
  --screenshot DIR      browser: save a full-page PNG of every page into DIR
  --profile DIR         browser: persistent profile; log in once with --show-
                        browser, then reuse the session
  --real-chrome         browser: use your installed Google Chrome instead of
                        bundled Chromium
  --locale LOCALE       browser: locale such as en-US or de-DE

web archives (Wayback Machine / archive.today):
  --wayback [WHEN]      read the archived copy instead of the live site:
                        latest (default), earliest, YYYY, YYYY-MM-DD, or
                        YYYYMMDDhhmmss. Works with every other option,
                        including --crawl and --item
  --archive-today       read archived copies from archive.today (best effort,
                        browser)
  --wayback-list        list every snapshot of each URL (one row per changed
                        capture)
  --wayback-urls        list every URL the Wayback Machine holds for each
                        domain
  --from DATE           archive lists: from this date (YYYY[MMDD])
  --to DATE             archive lists: up to this date (YYYY[MMDD])

business-licence leads (city open data):
  --licenses CITY       new businesses from a city's licence feed (repeatable,
                        or comma-separated). 'list' shows the cities. Also any
                        Socrata 'domain/dataset-id' with --date-field
  --since SINCE         licences issued since: 7d (default), 2w, 1m, 24h or
                        YYYY-MM-DD
  --license-type KEYWORD
                        only these kinds of business, e.g. restaurant, salon,
                        contractor (repeatable)
  --date-field DATE_FIELD
                        custom Socrata source: the column holding the licence
                        date
  --date-format {iso,yyyymmdd}
                        custom source date column format
  --licenses-enrich     look each business up on Google Maps; adds
                        lead_status: not_on_google | no_website | has_website,
                        plus phone, website, rating

daily runs:
  --new-only            output only rows that no earlier run of this same job
                        delivered (first run outputs all)
  --state FILE          where --new-only remembers delivered rows (default:
                        ~/.scrape-any/state/<job>.json)
  --reset-state         forget what this job delivered, then run

limits and politeness:
  --max-items MAX_ITEMS
                        hard cap on rows written; the run stops when reached
  --dedupe DEDUPE       dedupe by this field, 'auto' (default), or 'none'
  --delay DELAY         seconds between requests (default 1; robots.txt Crawl-
                        delay wins if larger)
  --ignore-robots       do not check robots.txt (only with the site owner's
                        permission)

examples:
  scrape-any example.com                                   everything on one page, as JSON
  scrape-any https://blog.example.com/post -F md           the article as clean Markdown
  scrape-any https://shop.example.com/c/shoes \
      --item ".product" --field name=h2 --field price=".price|re:[\d.,]+" \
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
  scrape-any --licenses chicago --since 7d --license-type restaurant -F csv -o new.csv
  scrape-any --licenses chicago,nyc --since 3d --licenses-enrich -F csv -o hot.csv   flags no-website
  scrape-any --licenses chicago --since 2d --new-only -F csv -o "new-$(date +%F).csv"   daily cron
  scrape-any --licenses list                               every supported city
  scrape-any --config job.json                             same options, from a JSON file

selectors: CSS (h1, .price, a::attr(href), h1::text), XPath (//h1/text()),
           and a regex filter suffix: ".price|re:[\d.]+"
modes:     auto (default) tries fast HTTP, then a stealth browser if blocked or empty;
           http never opens a browser; browser always uses the stealth browser.
```
