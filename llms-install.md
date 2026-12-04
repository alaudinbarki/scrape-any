# Installing the scrape-any MCP server (for AI agents such as Cline)

scrape-any is **not on PyPI yet**, so install it from GitHub.

## Requirements

- Python 3.12 or newer
- `uv` (recommended) or `pip`
- About 200 MB of disk for the stealth browser (only needed for JavaScript-heavy or bot-protected pages)

## Steps

1. Install the package with its MCP extra, straight from GitHub:

   ```bash
   uv tool install "scrape-any[mcp] @ git+https://github.com/alaudinbarki/scrape-any@v0.4.1"
   # or: pip install "scrape-any[mcp] @ git+https://github.com/alaudinbarki/scrape-any@v0.4.1"
   ```

2. Download the stealth browser once (optional; plain HTTP pages work without it):

   ```bash
   scrapling install
   ```

3. Add the server to the MCP client config:

   ```json
   {
     "mcpServers": {
       "scrape-any": { "command": "scrape-any-mcp" }
     }
   }
   ```

4. Check it: ask the agent to "scrape example.com as Markdown". The `scrape_page` tool should return the page.

No API keys or accounts are needed. The server respects robots.txt by default.
