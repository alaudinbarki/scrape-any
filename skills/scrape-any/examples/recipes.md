# Recipes

These were run against public demo sites built for scraping practice (toscrape.com).

## A product list to CSV, all pages

```bash
scrape-any https://books.toscrape.com/ \
  --item "article.product_pod" \
  --field title="h3 a::attr(title)" \
  --field price=".price_color|re:[\d.]+" \
  --field url="h3 a::attr(href)" \
  --next "li.next a" --max-pages 3 \
  -F csv -o books.csv
```

## A JavaScript-only page (auto mode switches to the browser by itself)

```bash
scrape-any https://quotes.toscrape.com/js/ --item .quote --field text=.text --field author=.author -F csv
# log shows: "page has almost no text without JavaScript -> switching to stealth browser"
```

## An article as Markdown

```bash
scrape-any https://example.com/blog/post -F md -o post.md
```

## A docs site packed for an LLM

```bash
scrape-any https://docs.example.com --crawl --max-pages 300 -F llms -o docs-pack/
# docs-pack/llms.txt (map) and docs-pack/llms-full.txt (all pages)
```

## Contacts for a list of company sites

```bash
printf "https://company-one.example\nhttps://company-two.example\n" > sites.txt
scrape-any -f sites.txt --contacts -F csv -o contacts.csv
```

## An old version of a page

```bash
scrape-any https://example.com --wayback 2005 -F md
scrape-any https://example.com --wayback-list --from 2010 --to 2013 -F csv
```

## Run the same job daily, get only new rows

```bash
scrape-any https://shop.example.com/new --item .product --field name=h2 --field url="a::attr(href)" \
  --new-only -F csv -o "new-$(date +%F).csv"
```
