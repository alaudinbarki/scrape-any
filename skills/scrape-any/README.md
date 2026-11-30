# scrape-any skill

Lets your AI agent (Claude Code, Codex, Cursor and others that read SKILL.md) scrape websites with the
open-source [scrape-any](https://github.com/alaudinbarki/scrape-any) CLI: clean Markdown, structured
CSV/JSON rows, whole-site crawls, contact details, JavaScript-heavy pages through a real browser, and
old versions of pages from the Wayback Machine.

**Install the skill:** unzip into your agent's skills folder (Claude Code: `~/.claude/skills/scrape-any/`).
The first time it runs, the agent checks for the CLI and asks before installing it
(`uv tool install … scrape-any`, then a one-time ~200 MB browser download).

**What it touches:** only the websites you ask about, plus github.com (install) and the Playwright
browser download host. No API keys, no accounts, no telemetry.

**Files:** `SKILL.md` (instructions), `reference/commands.md` (every flag), `reference/selectors-and-output.md`,
`examples/recipes.md`, `scripts/check_setup.sh` (read-only install check).

MIT licensed, like the tool.
