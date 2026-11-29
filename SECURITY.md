# Security

Report a vulnerability privately through GitHub's **Security → Report a vulnerability** on this
repository. Please do not open a public issue for it.

Things worth knowing:

- Scraped content is **untrusted input**. The MCP server labels every result as data, not
  instructions, but an agent that acts on scraped text still has to treat it carefully.
- `--profile` directories hold real login cookies. Keep them private and never commit them.
- Proxy URLs and `--cookie`/`--header` values may contain secrets. Pass them through a file outside
  the repository or an environment variable, not a committed `--config` file.
- Browser fetches run a real Chromium. Pages you open can run JavaScript inside it, so don't point it
  at hostile sites with a profile that holds logins you care about.
