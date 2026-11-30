#!/usr/bin/env bash
# Read-only check: is scrape-any installed and is its browser available? Installs nothing.
set -u
ok=1
if command -v scrape-any >/dev/null 2>&1; then
  echo "scrape-any: $(scrape-any --version 2>/dev/null)"
else
  echo "scrape-any: NOT INSTALLED (see SKILL.md section 1; ask the user before installing)"
  ok=0
fi
if command -v python3 >/dev/null 2>&1; then
  echo "python3: $(python3 --version 2>&1)"
fi
if command -v scrapling >/dev/null 2>&1; then
  echo "scrapling: found (run 'scrapling install' once if browser pages fail with a missing-browser error)"
else
  echo "scrapling: not on PATH (it comes with scrape-any)"
fi
if [ "$ok" = 1 ]; then echo "ready"; else exit 1; fi
