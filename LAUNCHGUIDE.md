# Scrape Any MCP Server

## Tagline
Read any web page as clean Markdown or JSON rows, straight from your AI agent.

## Description
scrape-any is an open-source MCP server (stdio) that lets Claude, Cursor or any MCP client read websites the
way a person sees them. It uses fast HTTP when that's enough and switches to a real browser when a page needs
JavaScript. It can also read pages as they were in the past, from the Wayback Machine.

Every result is wrapped in a notice that it is untrusted data, not instructions, so text on a web page can't
hijack your agent (prompt injection). robots.txt is checked by default and its Crawl-delay is honoured.

For developers, researchers and agencies who want an agent to read, extract and crawl the web without writing
scraper code. MIT licensed.

## Setup Requirements
No API keys or accounts are needed.
- Install (not on PyPI yet, so from GitHub): `uv tool install "scrape-any[mcp] @ git+https://github.com/alaudinbarki/scrape-any@v0.4.1"` (or the same spec with `pip install`), then run `scrapling install` once to download the browser (~200 MB). https://github.com/alaudinbarki/scrape-any#install

## Category
Search & Web

## Features
- Read a page as Markdown or full JSON, switching to a real browser automatically when needed
- Extract repeated records (products, listings, jobs) as JSON rows, with pagination
- Crawl many pages of a site from its links or sitemap
- Find emails, phones and social links per site
- List businesses that registered this week, from official city open data
- Capture the JSON responses a web app loads
- Take a full-page screenshot
- Read archived versions of a page, list its snapshots, or list every archived URL of a domain (Wayback Machine)
- Untrusted-content wrapper on every result against prompt injection
- Respects robots.txt and Crawl-delay by default

## Getting Started
- "Read https://example.com/pricing and summarise the plans"
- "Extract every product name and price from this category page as a table"
- "Show me how this page looked in March 2024"
- Tool: scrape_page — a page as Markdown or JSON
- Tool: extract_items — repeated records as JSON rows, with pagination
- Tool: crawl_site — many pages of a site with Markdown excerpts
- Tool: find_contacts — emails, phones and socials per site
- Tool: business_licenses — new businesses from a city licence feed
- Tool: capture_api — the JSON a web app loads
- Tool: screenshot — a full-page image
- Tool: wayback_page, wayback_snapshots, wayback_site_urls — archived pages and URLs

## Tags
web scraping, markdown, crawler, data extraction, wayback machine, web archive, json, screenshot, open data, research, mcp, agents

## Documentation URL
https://github.com/alaudinbarki/scrape-any#readme
