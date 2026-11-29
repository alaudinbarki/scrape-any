"""Pure-function tests: no network, no server."""

from __future__ import annotations

import io
import json

import pytest
from scrapling.parser import Selector

from scrape_any import archive, content, detect, discover, extract, output
from scrape_any.crawler import Collector, Job, Report

SHOP = """<html><body><div class="card"><h2>Hammer</h2><span class="price">Rs 1,200</span>
<a href="/p/h">view</a></div><div class="card"><h2>Saw</h2><span class="price">Rs 2,500.50</span>
<a href="/p/s">view</a></div></body></html>"""


# -- detect
def test_block_reason_status_and_markers():
    assert detect.block_reason(403, "<html></html>", "") == "HTTP 403"
    assert "cf-chl" in detect.block_reason(200, '<div id="cf-chl-widget"></div>', "")
    assert detect.block_reason(200, "<p>access denied</p>", "x" * 5000) is None  # weak marker on a real page
    assert detect.block_reason(200, "<p>access denied</p>", "short") is not None
    assert detect.block_reason(200, "<html><p>Hello</p></html>", "Hello world " * 200) is None


def test_js_reason():
    shell = '<html><script src=a></script><script src=b></script><div id="root"></div></html>'
    assert detect.js_reason(shell, "") is not None
    assert detect.js_reason("<p>" + "words " * 100 + "</p>", "words " * 100) is None


# -- content
def test_main_content_drops_navigation():
    html = """<html><body><nav><a href=/>Home</a><a href=/b>Blog</a></nav>
    <aside class="sidebar"><a href=/x>Related link text here</a></aside>
    <article><h1>Title</h1><p>Real paragraph one with enough words to count as prose.</p>
    <p>Real paragraph two, also long enough to be the main content.</p></article>
    <footer>Copyright</footer></body></html>"""
    md = content.to_markdown(html, "https://e.com/")
    assert "# Title" in md and "paragraph two" in md
    assert "Home" not in md and "Related link" not in md and "Copyright" not in md


def test_markdown_links_are_absolute():
    md = content.to_markdown(
        "<article><p>See <a href='/docs'>the docs</a> for more information today.</p></article>",
        "https://e.com/a/",
    )
    assert "https://e.com/docs" in md


# -- extract
def test_items_css_attr_and_regex():
    page = Selector(SHOP, url="https://shop.test/c")
    rows = extract.items(
        page,
        ".card",
        [("name", "h2"), ("price", ".price|re:[\\d,.]+"), ("url", "a::attr(href)")],
        "https://shop.test/c",
    )
    assert rows == [
        {"name": "Hammer", "price": "1,200", "url": "https://shop.test/p/h"},
        {"name": "Saw", "price": "2,500.50", "url": "https://shop.test/p/s"},
    ]


def test_xpath_selector():
    page = Selector(SHOP)
    assert extract.all_values(page, "//h2/text()") == ["Hammer", "Saw"]
    assert extract.first(page, "xpath://span[@class='price']/text()") == "Rs 1,200"


def test_regex_group():
    page = Selector(SHOP)
    assert extract.first(page, ".price|re:Rs ([\\d,]+)") == "1,200"


def test_emails_phones_socials():
    html = (
        '<a href="mailto:a@acme.io">a@acme.io</a> x@2x.png noreply@example.com sales%40acme.io '
        '<a href="tel:+14155550100">call</a>'
    )
    assert extract.emails(html) == ["a@acme.io", "sales@acme.io"]
    assert "+14155550100" in extract.phones("no numbers here", html)
    assert extract.phones("Call +92 300 1234567 today. Order 2024-01-01.") == ["+92 300 1234567"]
    s = extract.socials(
        [
            "https://www.linkedin.com/company/acme",
            "https://twitter.com/intent/tweet?x",
            "https://x.com/acme",
            "https://example.com/",
        ]
    )
    assert s == {"linkedin": ["https://www.linkedin.com/company/acme"], "twitter": ["https://x.com/acme"]}


def test_page_record_fields():
    html = """<html lang="en"><head><title> Acme </title><meta name="description" content="Tools.">
    <link rel="canonical" href="/home"><script type="application/ld+json">{"@type":"Thing"}</script></head>
    <body><h1>Acme</h1><table><tr><th>a</th></tr><tr><td>1</td></tr></table><img src="/i.png"></body></html>"""
    rec = extract.page_record(Selector(html), "https://acme.test/", markdown=True)
    assert rec["title"] == "Acme" and rec["description"] == "Tools." and rec["language"] == "en"
    assert rec["canonical"] == "https://acme.test/home"
    assert rec["tables"] == [[["a"], ["1"]]] and rec["jsonld"] == [{"@type": "Thing"}]
    assert rec["images"] == ["https://acme.test/i.png"] and "markdown" in rec


# -- discover
def test_parse_sitemap_index_and_urlset():
    idx = "<sitemapindex><sitemap><loc>https://a.test/s1.xml</loc></sitemap></sitemapindex>"
    assert discover.parse_sitemap(idx) == ([], ["https://a.test/s1.xml"])
    urlset = "<urlset><url><loc><![CDATA[https://a.test/x?a=1&amp;b=2]]></loc></url></urlset>"
    assert discover.parse_sitemap(urlset) == (["https://a.test/x?a=1&b=2"], [])


# -- archive
def test_archive_dates():
    assert archive.normalize_when("2019-05-01") == "20190501"
    assert archive.normalize_when("earliest") == "1"
    assert len(archive.normalize_when("latest")) == 14
    with pytest.raises(ValueError):
        archive.normalize_when("yesterday")
    assert archive.normalize_when("2015") == "20150701" and archive.normalize_when("2015-03") == "20150315"
    assert (
        archive.snapshot_url("https://a.test/x", "2015")
        == "https://web.archive.org/web/20150701id_/https://a.test/x"
    )
    assert (
        archive.snapshot_time("https://web.archive.org/web/20150102000131id_/http://a.test/")
        == "2015-01-02T00:01:31Z"
    )
    assert (
        archive.archive_today_url("https://a.test/", "earliest")
        == "https://archive.ph/oldest/https://a.test/"
    )
    assert archive.is_archive_url("https://web.archive.org/web/1/x") and not archive.is_archive_url(
        "https://a.test"
    )


class FakeResp:
    def __init__(self, body, status=200):
        self.body, self.status = body.encode(), status


def test_wayback_snapshots_parse():
    body = json.dumps(
        [archive.CDX_FIELDS, ["20100102003410", "http://a.test/", "200", "text/html", "D1", "700"]]
    )
    seen = {}

    def get(url):
        seen["url"] = url
        return FakeResp(body)

    rows = archive.snapshots(get, "a.test", date_from="2010", date_to="2012-12-31")
    assert "from=2010" in seen["url"] and "to=20121231" in seen["url"] and "collapse=digest" in seen["url"]
    assert rows[0]["snapshot_time"] == "2010-01-02T00:34:10Z"
    assert rows[0]["raw_url"] == "https://web.archive.org/web/20100102003410id_/http://a.test/"
    assert archive.snapshots(lambda u: FakeResp(""), "a.test") == []
    with pytest.raises(RuntimeError):
        archive.snapshots(lambda u: FakeResp("", 503), "a.test")


def test_wayback_site_urls_query():
    seen = {}

    def get(url):
        seen["url"] = url
        return FakeResp("[]")

    archive.site_urls(get, "https://www.a.test/page")
    assert (
        "url=a.test" in seen["url"] and "matchType=domain" in seen["url"] and "collapse=urlkey" in seen["url"]
    )


# -- collector / job
def test_collector_cap_and_dedupe():
    rep = Report()
    c = Collector(max_items=2, dedupe="auto", report=rep)
    assert c.add({"_kind": "item", "a": "1"})
    assert not c.add({"_kind": "item", "a": "1"})  # duplicate
    assert c.add({"_kind": "item", "a": ""})
    assert not c.add({"_kind": "item", "a": "3"})  # over the cap
    assert rep.rows == 2 and rep.duplicates == 1 and rep.cap_hit and rep.empty_fields == {"a": 1}


def test_job_validation():
    with pytest.raises(ValueError):
        Job(urls=[]).validate()
    with pytest.raises(ValueError):
        Job(urls=["a.test"], fields=[("a", "b")]).validate()
    with pytest.raises(ValueError):
        Job(urls=["a.test"], item=".x").validate()
    with pytest.raises(ValueError):
        Job(urls=["a.test"], wayback="nonsense").validate()
    j = Job(urls=["a.test"], wayback="2015")
    j.validate()
    assert j.urls == ["https://a.test"] and j.respect_robots is False


# -- output
def test_csv_flattens_lists_and_dicts():
    buf = io.StringIO()
    output.write_csv(
        [{"_kind": "contacts", "site": "a", "emails": ["x@a.io", "y@a.io"], "socials": {"x": ["u"]}}], buf
    )
    lines = buf.getvalue().strip().splitlines()
    assert lines[0] == "site,emails,socials" and lines[1] == "a,x@a.io; y@a.io,x: u"


def test_llms_pack(tmp_path):
    rows = [
        {
            "_kind": "page",
            "url": "https://a.test/",
            "title": "A",
            "description": "Site A",
            "markdown": "Hello",
        },
        {"_kind": "page", "url": "https://a.test/docs/x", "title": "X", "markdown": "Doc"},
    ]
    a, b = output.llms_pack(rows, tmp_path)
    t = a.read_text()
    assert t.startswith("# A\n\n> Site A") and "## Docs" in t and "[X](https://a.test/docs/x)" in t
    assert "Source: https://a.test/docs/x" in b.read_text()


# -- Google Maps place parsing (synthetic record with the live layout's array positions)
def _place_array():
    from scrape_any import maps  # noqa: F401

    d = [None] * 210
    d[4] = [
        None,
        None,
        "$$",
        [["https://search.google.com/local/reviews?placeid=P1"]],
        None,
        None,
        None,
        4.7,
        123,
    ]
    d[7] = ["/url?q=https://acme.pk/&opi=1"]
    d[9] = [None, None, 31.5, 74.3]
    d[10] = "0x1:0x2"
    d[11] = "Acme Dental"
    d[13] = ["Dental clinic", "Dentist"]
    d[18] = "Acme Dental, Main Blvd, Lahore"
    d[30] = "Asia/Karachi"
    d[78] = "ChIJ-test"
    d[178] = [["+92 300 0000000"]]
    d[183] = [None, None, [None, None, ["GCV3+Q2 Lahore"]]]
    d[203] = [
        [
            ["Monday", 1, [2026, 11, 30], [["11 AM–9 PM", [[11], [21]]]]],
            ["Sunday", 7, [2026, 11, 29], [["Closed"]]],
        ]
    ]
    jd = [None] * 7
    jd[6] = d
    return ")]}'\n" + json.dumps(jd)


def test_parse_place():
    from scrape_any import maps

    row = maps.parse_place(_place_array(), "https://www.google.com/maps/place/Acme")
    assert row["name"] == "Acme Dental" and row["category"] == "Dental clinic"
    assert row["address"] == "Main Blvd, Lahore"  # name prefix removed
    assert row["website"] == "https://acme.pk/"  # Google redirect unwrapped
    assert row["phone"] == "+92 300 0000000" and row["rating"] == 4.7 and row["reviews_count"] == 123
    assert (row["latitude"], row["longitude"]) == (31.5, 74.3) and row["plus_code"] == "GCV3+Q2 Lahore"
    assert row["hours"] == {"Monday": "11 AM–9 PM", "Sunday": "Closed"}
    assert row["price_range"] == "$$" and row["place_id"] == "ChIJ-test"
    assert maps.parse_place("not json") is None and maps.parse_place(")]}'[1,2]") is None


def test_maps_job_keeps_queries_and_dedupes_by_place():
    j = Job(urls=["dentists in Lahore"], maps=True)
    j.validate()
    assert j.urls == ["dentists in Lahore"]
    rep = Report()
    c = Collector(None, "auto", rep)
    assert c.add({"_kind": "maps", "place_id": "A", "name": "x"})
    assert not c.add({"_kind": "maps", "place_id": "A", "name": "x (other link)"})
    assert rep.duplicates == 1


def test_maps_link_dedupe_key():
    from scrape_any import maps

    a = "https://www.google.com/maps/place/A/data=!4m7!3m6!1s0x39:0xce!8m2?authuser=0&hl=en"
    b = "https://www.google.com/maps/place/A+Clinic/data=!4m7!3m6!1s0x39:0xce!8m2?rclk=1"
    assert maps.PLACE_ID_RE.search(a).group(1) == maps.PLACE_ID_RE.search(b).group(1) == "0x39:0xce"
