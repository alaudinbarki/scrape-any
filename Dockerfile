# scrape-any with the stealth browser preinstalled.
#   docker build -t scrape-any .
#   docker run --rm scrape-any example.com -F md
#   docker run --rm -v "$PWD/out:/out" scrape-any example.com --crawl -F llms -o /out/
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install ".[mcp]" && scrapling install --force \
    && useradd --create-home scraper && mkdir -p /out && chown scraper /out
# The browser was installed for root; make it readable by the runtime user.
RUN cp -r /root/.cache /home/scraper/.cache 2>/dev/null || true; chown -R scraper /home/scraper
USER scraper
ENTRYPOINT ["scrape-any"]
CMD ["--help"]
