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


# -- business licences
def test_licence_normalize_chicago_and_nyc_shapes():
    from scrape_any import licenses as L

    chi = L.normalize(
        {
            "doing_business_as_name": "PAZZA PIZZA",
            "legal_name": "PAZZA LLC",
            "address": "2037 W ROSCOE ST 1",
            "city": "CHICAGO",
            "state": "IL",
            "zip_code": "60618",
            "business_activity": "Food",
            "license_start_date": "2026-11-25T00:00:00.000",
            "license_number": "123",
            "latitude": "41.94",
            "longitude": "-87.68",
        },
        L.SOURCES["chicago"],
    )
    assert chi["name"] == "Pazza Pizza" and chi["legal_name"] == "PAZZA LLC" and chi["category"] == "Food"
    assert (
        chi["address"] == "2037 W Roscoe St 1"
        and chi["city"] == "Chicago"
        and chi["start_date"] == "2026-11-25"
    )
    assert (chi["latitude"], chi["longitude"]) == (41.94, -87.68) and chi["license_id"] == "123"
    nyc = L.normalize(
        {
            "business_name": "Forte Renovation L.L.C.",
            "address_building": "462",
            "address_street_name": "43RD ST",
            "contact_phone": "9176810243",
            "license_creation_date": "2026-11-20T00:00:00.000",
            "location": {"type": "Point", "coordinates": [-74.0, 40.6]},
        },
        L.SOURCES["nyc"],
    )
    assert nyc["address"] == "462 43Rd St" and nyc["phone"] == "+1 917-681-0243"
    assert (nyc["latitude"], nyc["longitude"]) == (40.6, -74.0)  # GeoJSON order swapped
    sea = L.normalize(
        {
            "trade_name": "SMALL RICE STUDIOS",
            "license_start_date": "20261129",
            "latitude": "0",
            "longitude": "0",
        },
        L.SOURCES["seattle"],
    )
    assert sea["start_date"] == "2026-11-29" and sea["latitude"] is None  # 0,0 means not geocoded


def test_licence_query_dates_types_and_future_cap():
    from datetime import UTC, datetime

    from scrape_any import licenses as L

    now = datetime(2026, 11, 29, 12, tzinfo=UTC)
    assert L.parse_since("7d", now) == datetime(2026, 11, 22, 12, tzinfo=UTC)
    assert L.parse_since("2026-11-01", now).day == 1
    with pytest.raises(ValueError):
        L.parse_since("soon", now)
    url = L.build_query(L.SOURCES["chicago"], L.parse_since("7d", now), now, ["food", "salon"], 1000, 0)
    from urllib.parse import parse_qs, urlparse

    q = parse_qs(urlparse(url).query)
    where = q["$where"][0]
    assert (
        "license_start_date >= '2026-11-22T12:00:00'" in where
        and "license_start_date <= '2026-11-29T12:00:00'" in where
    )
    assert "application_type='ISSUE'" in where and "upper(business_activity) like '%SALON%'" in where
    sea = L.build_query(L.SOURCES["seattle"], L.parse_since("7d", now), now, [], 10, 0)
    assert "'20261122'" in parse_qs(urlparse(sea).query)["$where"][0]  # text dates compared as YYYYMMDD


def test_licence_resolve_custom_and_errors():
    from scrape_any import licenses as L

    src = L.resolve("https://data.example.gov/resource/abcd-1234.json", date_field="issued")
    assert (src.domain, src.dataset, src.date_field) == ("data.example.gov", "abcd-1234", "issued")
    with pytest.raises(ValueError):
        L.resolve("data.example.gov/abcd-1234")  # custom source needs a date field
    with pytest.raises(ValueError):
        L.resolve("atlantis")


def test_licence_fetch_pages_until_short_page():
    from datetime import UTC, datetime

    from scrape_any import licenses as L

    calls = []

    def get(url):
        calls.append(url)
        n = 2 if len(calls) == 1 else 1
        return FakeResp(json.dumps([{"doing_business_as_name": f"Biz {len(calls)}-{i}"} for i in range(n)]))

    rows = L.fetch(get, L.SOURCES["chicago"], datetime(2026, 11, 1, tzinfo=UTC), page_size=2)
    assert len(rows) == 3 and len(calls) == 2 and "%24offset=2" in calls[1]
    with pytest.raises(RuntimeError):
        L.fetch(
            lambda u: FakeResp('{"error": true, "message": "bad"}'),
            L.SOURCES["chicago"],
            datetime(2026, 11, 1, tzinfo=UTC),
        )


def test_licence_name_match_and_street_only():
    from scrape_any import licenses as L

    assert L.name_match("Pazza Pizza LLC", "Pazza Pizza") == 1.0
    assert L.name_match("Mclovin Mini Mart", "Family Dollar") == 0.0
    assert L.street_only("2852 W Devon Ave 1St") == "2852 W Devon Ave"
    assert L.street_only("5400 Playa Vista Drive Apt # 1") == "5400 Playa Vista Drive"
    assert L.street_only("462 43Rd St") == "462 43Rd St"


def test_licence_job_needs_no_urls():
    j = Job(urls=[], licenses=["chicago"], since="3d")
    j.validate()
    with pytest.raises(ValueError):
        Job(urls=[], licenses=["atlantis"]).validate()


# -- licence -> Google Maps decision (no browser: maps calls are faked)
def _lookup(monkeypatch, state, places):
    from scrape_any import crawler, maps
    from scrape_any.crawler import Runner

    monkeypatch.setattr(
        maps,
        "search_detail",
        lambda *a, **k: {"state": state, "links": [f"u{i}" for i in range(len(places))]},
    )
    it = iter(places)
    monkeypatch.setattr(maps, "place", lambda *a, **k: next(it))
    r = Runner(Job(urls=[], licenses=["chicago"]))
    row = {
        "name": "Pazza Pizza",
        "legal_name": "",
        "address": "2037 W Roscoe St 1",
        "city": "Chicago",
        "state": "IL",
    }
    return crawler.Runner._maps_lookup(r, object(), row)


def _place(name, address, website=""):
    return {
        "name": name,
        "address": address,
        "website": website,
        "rating": 4.5,
        "reviews_count": 9,
        "maps_url": "m",
        "phone": "",
    }


def test_unreadable_google_is_never_not_on_google(monkeypatch):
    assert _lookup(monkeypatch, "unreadable", [])["lead_status"] == "lookup_failed"
    assert _lookup(monkeypatch, "results", [None, None])["lead_status"] == "lookup_failed"


def test_google_no_results_is_not_on_google(monkeypatch):
    assert _lookup(monkeypatch, "none", [])["lead_status"] == "not_on_google"


def test_other_branch_is_not_this_location(monkeypatch):
    out = _lookup(
        monkeypatch, "results", [_place("Pazza Pizza", "1158 W Taylor St, Chicago", "https://p.example")]
    )
    assert out["lead_status"] == "not_on_google" and "another location" in out["google_note"]


def test_same_name_same_street_number_matches(monkeypatch):
    out = _lookup(
        monkeypatch,
        "results",
        [_place("Pazza Pizza", "1158 W Taylor St"), _place("Pazza Pizza", "2037 W Roscoe St, Chicago")],
    )
    assert out["lead_status"] == "no_website" and out["maps_match"] == 1.0


def test_same_location_helper():
    from scrape_any import licenses as L

    assert L.same_location("2037 W Roscoe St 1", "1158 W Taylor St") is False
    assert L.same_location("2037 W Roscoe St", "2037 W Roscoe St, Chicago") is True
    assert L.same_location("W Roscoe St", "2037 W Roscoe St") is None
    assert L.same_location("12 Main St", "120 Main St") is False
