# 04 — Design Brief Doc

Status: FILLED 2026-11-29. scrape-any has no graphical UI; its interfaces are the CLI, the Python
API and MCP tool descriptions. This brief records the design rules those follow, from `cli.py`,
`output.py` and `mcp_server.py`.

## 1. Interface principles

- **One command, sensible defaults.** `scrape-any URL` works with no flags: auto mode, JSON, robots on,
  1 s delay. Every flag is an addition, never a requirement.
- **Never silent.** Each page logs one line (`ok URL via=http|browser status=… rows=…`, plus the
  switch reason). Each run ends with one plain summary line on stderr, and data goes to stdout or `-o`,
  so piping is safe.
- **Plain words in messages.** Failures say what to try next: "still blocked … Try --cloudflare,
  --proxy, or --show-browser."
- **Same vocabulary everywhere.** CLI flags, `Job` fields, `--config` keys and MCP parameters use the
  same names (`item`, `field`, `next`, `max-pages`, `wayback`…).

## 2. CLI help layout (`build_parser`)

Option groups in this order: output · extraction · navigation · fetching · web archives · limits and
politeness, followed by an examples block covering every major use case. The help text says what each
option does, not how it works inside.

## 3. Output shape rules (`output.py`, `extract.page_record`)

- Field names are lowercase snake_case and stable: `url, status, title, description, canonical,
  language, h1, h2, og_image, emails, phones, socials, links, images, tables, jsonld, text,
  word_count, fetched_via`, plus `markdown`, `api`, `screenshot`, `snapshot_url` and `snapshot_time`
  when relevant.
- Item rows always start with `source_url`, then the user's fields in the order given.
- CSV never holds huge cells: text, Markdown and JSON-LD are dropped, and links, images, tables and
  API calls become `*_count`.

## 4. Agent-facing design (MCP)

- Tool descriptions are written for a model: what it returns, when to use it, selector syntax inline.
- Results are bounded (`max_chars`), labelled untrusted, and include the run report so the agent can
  tell an empty page from a blocked one.

## 5. Not applicable

No colours, themes or visual tokens: the tool has no screen of its own. The README is the only
"designed" surface, and it leads with a task → command table.
