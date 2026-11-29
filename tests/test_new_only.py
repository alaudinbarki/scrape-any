"""--new-only: daily runs output only rows earlier runs did not deliver."""

from __future__ import annotations

import json

import pytest

from scrape_any import cli, output
from scrape_any.crawler import Job, Runner, run
from scrape_any.fetcher import FetchOptions
from scrape_any.state import SeenStore, default_path, key_hash

ITEMS = ["--item", ".card", "--field", "name=h2", "--mode", "http", "--delay", "0", "-q"]


def _csv_names(path):
    lines = path.read_text().strip().splitlines()
    return [ln.split(",")[1] for ln in lines[1:]]


def test_second_run_outputs_nothing(site, tmp_path):
    state = tmp_path / "s.json"
    out1, out2 = tmp_path / "1.csv", tmp_path / "2.csv"
    args = [
        f"{site}/list1.html",
        "--next",
        "a.next",
        *ITEMS,
        "--new-only",
        "--state",
        str(state),
        "-F",
        "csv",
    ]
    assert cli.main([*args, "-o", str(out1)]) == 0
    assert _csv_names(out1) == ["Hammer", "Saw", "Chisel", "File"]
    assert json.loads(state.read_text())["count"] == 4
    assert cli.main([*args, "-o", str(out2)]) == 0  # nothing new is still success
    assert _csv_names(out2) == []


def test_only_the_new_rows_come_out(site, tmp_path):
    state = tmp_path / "s.json"
    first = Job(
        urls=[f"{site}/list1.html"],
        item=".card",
        fields=[("name", "h2")],
        fetch=FetchOptions(mode="http"),
        delay=0,
        new_only=True,
        state_path=str(state),
    )
    rows, rep = run(first)
    assert [r["name"] for r in rows] == ["Hammer", "Saw"] and rep.first_run
    second = Job(
        urls=[f"{site}/list1.html"],
        item=".card",
        fields=[("name", "h2")],
        next_sel="a.next",
        fetch=FetchOptions(mode="http"),
        delay=0,
        new_only=True,
        state_path=str(state),
    )
    rows, rep = run(second)
    assert [r["name"] for r in rows] == ["Chisel", "File"]  # page 2 is new; page 1 was delivered
    assert rep.already_seen == 2 and rep.first_run is False
    assert "2 already delivered before" in rep.summary()


def test_failed_write_marks_nothing_seen(site, tmp_path, monkeypatch):
    state = tmp_path / "s.json"

    def boom(*a, **k):
        raise OSError("disk full")

    monkeypatch.setattr(output, "write", boom)
    with pytest.raises(OSError):
        cli.main(
            [
                f"{site}/list1.html",
                *ITEMS,
                "--new-only",
                "--state",
                str(state),
                "-F",
                "csv",
                "-o",
                str(tmp_path / "x.csv"),
            ]
        )
    assert not state.exists()


def test_reset_state(site, tmp_path):
    state = tmp_path / "s.json"
    args = [f"{site}/list1.html", *ITEMS, "--new-only", "--state", str(state), "-F", "csv"]
    cli.main([*args, "-o", str(tmp_path / "a.csv")])
    cli.main([*args, "--reset-state", "-o", str(tmp_path / "b.csv")])
    assert _csv_names(tmp_path / "b.csv") == ["Hammer", "Saw"]


def test_seen_licences_skip_the_maps_lookup(tmp_path, monkeypatch):
    from scrape_any import crawler, licenses

    feed = [
        licenses.normalize(
            {"doing_business_as_name": n, "address": f"{i} Main St"}, licenses.SOURCES["chicago"]
        )
        for i, n in enumerate(["Alpha Cafe", "Beta Salon"])
    ]
    monkeypatch.setattr(licenses, "fetch", lambda *a, **k: [dict(r) for r in feed])
    lookups = []

    def fake_lookup(self, sess, row):
        lookups.append(row["name"])
        return {"lead_status": "not_on_google"}

    monkeypatch.setattr(crawler.Runner, "_maps_lookup", fake_lookup)
    monkeypatch.setattr(crawler.Fetcher, "_browser_session", lambda self: object())
    job = dict(
        urls=[],
        licenses=["chicago"],
        licenses_enrich=True,
        new_only=True,
        state_path=str(tmp_path / "s.json"),
        delay=0,
    )
    rows, _ = run(Job(**job))
    assert len(rows) == 2 and lookups == ["Alpha Cafe", "Beta Salon"]
    feed.append(
        licenses.normalize(
            {"doing_business_as_name": "Gamma Deli", "address": "9 Main St"}, licenses.SOURCES["chicago"]
        )
    )
    rows, rep = run(Job(**job))
    assert [r["name"] for r in rows] == ["Gamma Deli"] and lookups[2:] == ["Gamma Deli"]
    assert rep.already_seen == 2


def test_store_prunes_old_keys_and_signature_ignores_dates(tmp_path):
    p = tmp_path / "s.json"
    p.write_text(json.dumps({"seen": {"old": "2020-01-01", "recent": "2099-01-01"}}))
    st = SeenStore(p, keep_days=30)
    assert "old" in st and not st.first_run
    st.save()
    assert set(json.loads(p.read_text())["seen"]) == {"recent"}
    a = Job(urls=[], licenses=["chicago"], since="2d")
    b = Job(urls=[], licenses=["chicago"], since="30d", max_items=5)
    assert default_path(a) == default_path(b)  # same job, different window -> one memory
    assert default_path(a) != default_path(Job(urls=[], licenses=["nyc"]))
    assert len(key_hash(("license", "chicago", "x", "y"))) == 20


def test_runner_without_new_only_has_no_store():
    assert Runner(Job(urls=["a.test"])).store is None
