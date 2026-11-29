"""A local test website so the suite runs offline and deterministically."""

from __future__ import annotations

import gzip
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

SITE = Path(__file__).parent / "fixtures" / "site"


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *a):  # keep test output quiet
        pass

    def _send(self, body: bytes, ctype: str, status: int = 200):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        host = f"127.0.0.1:{self.server.server_port}"
        path = self.path.split("?")[0]
        if path == "/robots.txt":
            return self._send(
                (SITE / "robots.txt.tmpl").read_text().replace("HOST", host).encode(), "text/plain"
            )
        if path == "/sitemap_index.xml":
            return self._send(
                (SITE / "sitemap_index.xml").read_text().replace("HOST", host).encode(), "application/xml"
            )
        if path == "/sitemap-pages.xml.gz":
            xml = (SITE / "sitemap-pages.xml").read_text().replace("HOST", host).encode()
            return self._send(gzip.compress(xml), "application/gzip")
        if path == "/forbidden.html":
            return self._send(b"<html><body>Access denied</body></html>", "text/html", 403)
        if path == "/api/items.json":
            return self._send(b'{"items":[{"id":1,"name":"Hammer"}]}', "application/json")
        return super().do_GET()


@pytest.fixture(scope="session")
def site():
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=str(SITE)))
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


@pytest.fixture(scope="session", autouse=True)
def _quiet():
    from scrape_any.fetcher import quiet_scrapling

    quiet_scrapling()
