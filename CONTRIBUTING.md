# Contributing

Thanks for helping. The short version:

1. `uv venv && uv pip install -e ".[dev]"` (and `scrapling install` if you touch browser code).
2. Read the six design docs in [`docs/`](docs/) first. They describe the system as built.
3. Write a test first. Tests run **offline** against the local site in `tests/fixtures/site`
   (served by `tests/conftest.py`). Add pages there rather than hitting the internet.
4. `pytest -q && ruff check src tests && ruff format --check src tests` must pass.
5. If you change behaviour, scope, flags or output fields, update the matching `docs/0?-*.md`,
   the README, and `CHANGELOG.md` in the same pull request.

Good first contributions: new bot-wall markers in `src/scrape_any/detect.py` (with a fixture that
shows the marker), new output formats in `output.py`, and better main-content scoring in `content.py`.

Please do not add features whose main purpose is getting around authentication or paywalls.
