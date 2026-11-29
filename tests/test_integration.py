"""End-to-end runs against the local test website (HTTP mode, no browser, no internet)."""

from __future__ import annotations

import json

from scrape_any import cli, scrape
from scrape_any.crawler import Job, Runner, run
from scrape_any.fetcher import FetchOptions

HTTP = {"mode": "http", "delay": 0}


def test_page_record(site):
    page = scrape(f"{site}/", **HTTP)[0]
    assert page["title"] == "Acme Tools" and page["description"] == "Acme makes tools."
    assert page["emails"] == ["sales@acme.test"] and "+92 300 1234567" in page["phones"]
    assert page["socials"] == {
        "linkedin": ["https://www.linkedin.com/company/acme"],
        "twitter": ["https://twitter.com/acme"],
    }
    assert page["tables"] == [[["Tool", "Price"], ["Hammer", "10"], ["Saw", "15"]]]
    assert page["jsonld"] == [{"@type": "Organization", "name": "Acme"}]
    assert page["og_image"] == f"{site}/img/og.png" and page["fetched_via"] == "http"


def test_items_pagination_and_dedupe(site):
    rows, rep = scrape(
        f"{site}/list1.html",
        item=".card",
        next_sel="a.next",
        report=True,
        fields={"name": "h2", "price": ".price|re:[\\d,]+", "url": "a::attr(href)"},
        **HTTP,
    )
    assert [r["name"] for r in rows] == ["Hammer", "Saw", "Chisel", "File"]
    assert rows[0]["url"] == f"{site}/p/hammer.html" and rows[0]["price"] == "1,200"
    assert rep.duplicates == 1 and rep.pages_ok == 2 and rep.empty_fields["price"] == 1


def test_max_items_cap(site):
    rows, rep = scrape(
        f"{site}/list1.html",
        item=".card",
        fields={"name": "h2"},
        next_sel="a.next",
        max_items=2,
        report=True,
        **HTTP,
    )
    assert len(rows) == 2 and rep.cap_hit


def test_crawl_respects_robots_and_skips_files(site):
    rows, rep = scrape(f"{site}/", crawl=True, max_pages=20, report=True, **HTTP)
    urls = {r["url"] for r in rows}
    assert f"{site}/blog/one.html" in urls and f"{site}/blog/two.html" in urls
    assert not any("/private/" in u for u in urls)
    assert not any(u.endswith(".pdf") for u in urls)
    assert rep.robots_skipped == 1


def test_ignore_robots(site):
    rows = scrape(f"{site}/private/secret.html", respect_robots=False, **HTTP)
    assert rows[0]["title"] == "Secret"


def test_sitemap_index_gz(site):
    rows = scrape(f"{site}/", sitemap=True, include=r"/blog/", **HTTP)
    urls = sorted(r["url"] for r in rows)
    assert urls == [f"{site}/", f"{site}/blog/one.html", f"{site}/blog/two.html"]


def test_contacts_merges_contact_page(site):
    row = scrape(f"{site}/", contacts=True, **HTTP)[0]
    assert row["emails"] == ["help@acme.test", "sales@acme.test"]
    assert "+1-415-555-0100" in row["phones"]
    assert row["socials"]["instagram"] == ["https://instagram.com/acme.tools"]
    assert f"{site}/contact.html" in row["pages_checked"]


def test_markdown_main_content(site):
    page = scrape(f"{site}/blog/one.html", markdown=True, **HTTP)[0]
    md = page["markdown"]
    assert md.startswith("# Why steel matters") and "Rockwell hardness" in md
    assert "Related one" not in md and "Newsletter" not in md


def test_blocked_and_http_errors_reported(site):
    rows, rep = run(
        Job(
            urls=[f"{site}/forbidden.html", f"{site}/challenge.html", f"{site}/missing.html"],
            fetch=FetchOptions(mode="http", retries=0),
            delay=0,
        )
    )
    assert rows == [] and rep.blocked == 2 and rep.pages_failed == 1 and len(rep.failures) == 3


def test_auto_mode_flags_js_shell_for_browser(site, monkeypatch):
    """In auto mode an empty JS shell must be sent to the browser; we stub the browser to check that."""
    from scrape_any import fetcher as fmod

    called = {}

    def fake_browser(self, url, cloudflare=None):
        called["url"] = url
        return fmod.FetchResult(self.http(url.replace("js.html", "index.html")), "browser")

    monkeypatch.setattr(fmod.Fetcher, "browser", fake_browser)
    rows = scrape(f"{site}/js.html", delay=0)
    assert called["url"].endswith("/js.html") and rows[0]["fetched_via"] == "browser"


def test_auto_mode_escalates_when_item_selector_misses(site, monkeypatch):
    from scrape_any import fetcher as fmod

    calls = []

    def fake_browser(self, url, cloudflare=None):
        calls.append(url)
        return fmod.FetchResult(self.http(f"{url.rsplit('/', 1)[0]}/list2.html"), "browser")

    monkeypatch.setattr(fmod.Fetcher, "browser", fake_browser)
    rows = scrape(f"{site}/index.html", item=".card", fields={"name": "h2"}, delay=0)
    assert calls and [r["name"] for r in rows] == ["Chisel", "File"]


def test_wayback_mode_maps_urls(site, monkeypatch):
    """--wayback fetches the archive URL but reports the original URL and resolves links against it."""
    r = Runner(Job(urls=["https://acme.test/"], wayback="2015", fetch=FetchOptions(mode="http"), delay=0))
    assert r._fetch_url("https://acme.test/") == "https://web.archive.org/web/20150701id_/https://acme.test/"
    assert r._fetch_url("https://web.archive.org/web/1/x") == "https://web.archive.org/web/1/x"

    from scrape_any import fetcher as fmod

    real_http = fmod.Fetcher.http

    def fake_http(self, url, **kw):
        resp = real_http(self, f"{site}/index.html", **kw)
        return resp

    monkeypatch.setattr(fmod.Fetcher, "http", fake_http)
    page = scrape("https://acme.test/", wayback="2015", **HTTP)[0]
    assert page["url"] == "https://acme.test/"
    assert "https://acme.test/blog/one.html" in page["links"]
    assert "snapshot_url" in page and "snapshot_time" in page


def test_cli_csv_and_report(site, tmp_path, capsys):
    out, rep = tmp_path / "o.csv", tmp_path / "r.json"
    code = cli.main(
        [
            f"{site}/list1.html",
            "--mode",
            "http",
            "--delay",
            "0",
            "--item",
            ".card",
            "--field",
            "name=h2",
            "--field",
            "price=.price",
            "-F",
            "csv",
            "-o",
            str(out),
            "--report",
            str(rep),
            "-q",
        ]
    )
    assert code == 0
    lines = out.read_text().strip().splitlines()
    assert lines[0] == "source_url,name,price" and len(lines) == 3
    assert json.loads(rep.read_text())["duplicates"] == 1
    assert "done:" in capsys.readouterr().err


def test_cli_config_file_and_jsonl(site, tmp_path):
    cfg = tmp_path / "job.json"
    cfg.write_text(
        json.dumps({"item": ".card", "field": ["name=h2"], "next": "a.next", "mode": "http", "delay": 0})
    )
    out = tmp_path / "o.jsonl"
    assert cli.main([f"{site}/list1.html", "--config", str(cfg), "-F", "jsonl", "-o", str(out), "-q"]) == 0
    names = [json.loads(line)["name"] for line in out.read_text().splitlines()]
    assert names == ["Hammer", "Saw", "Chisel", "File"]


def test_cli_markdown_per_page_dir(site, tmp_path):
    d = tmp_path / "md"
    assert (
        cli.main(
            [
                f"{site}/",
                "--crawl",
                "--depth",
                "1",
                "--max-pages",
                "3",
                "--mode",
                "http",
                "--delay",
                "0",
                "-F",
                "md",
                "-o",
                str(d) + "/",
                "-q",
            ]
        )
        == 0
    )
    files = list(d.glob("*.md"))
    assert len(files) == 3 and all(f.read_text().startswith("<!-- source:") for f in files)


def test_cli_exit_code_when_everything_fails(site):
    assert cli.main([f"{site}/missing.html", "--mode", "http", "--retries", "0", "-q"]) == 1
