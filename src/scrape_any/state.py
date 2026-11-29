"""--new-only: remember which rows a job already delivered, so daily runs output only new ones.

Each job gets one small JSON file of row keys and the date each was first seen. The key is the same
one the de-duplicator uses (licence: city + name + address; Maps: place ID; page: URL; item: all of
its fields), hashed to keep the file small. Rows are recorded only after the output was written, so
an interrupted run never marks a lead as seen without delivering it.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

STATE_DIR = Path(os.environ.get("SCRAPE_ANY_STATE_DIR", "~/.scrape-any/state")).expanduser()
KEEP_DAYS = 180


def key_hash(key) -> str:
    return hashlib.sha1(json.dumps(key, default=str, ensure_ascii=False).encode()).hexdigest()[:20]


def job_signature(job) -> dict:
    """What makes two runs 'the same job'. Dates and limits are left out on purpose, so a daily
    '--since 2d' run and a one-off '--since 30d' run of the same city share one memory."""
    return {
        "urls": sorted(job.urls),
        "licenses": sorted(job.licenses),
        "license_types": sorted(t.lower() for t in job.license_types),
        "maps": job.maps,
        "item": job.item,
        "fields": job.fields,
        "select": job.select,
        "contacts": job.contacts,
        "crawl": job.crawl,
        "sitemap": job.sitemap,
        "wayback": job.wayback,
        "wayback_list": job.wayback_list,
        "wayback_urls": job.wayback_urls,
    }


def default_path(job) -> Path:
    sig = key_hash(job_signature(job))
    first = (job.licenses or job.urls or ["job"])[0]
    label = "".join(c if c.isalnum() else "-" for c in first.lower())[:40].strip("-") or "job"
    return STATE_DIR / f"{label}-{sig[:10]}.json"


class SeenStore:
    def __init__(self, path: str | Path, job=None, keep_days: int = KEEP_DAYS):
        self.path = Path(path).expanduser()
        self.keep_days = keep_days
        self.job_desc = job_signature(job) if job is not None else {}
        self.seen: dict[str, str] = {}
        self.pending: dict[str, str] = {}
        self.first_run = True
        if self.path.exists():
            data = json.loads(self.path.read_text() or "{}")
            self.seen = dict(data.get("seen", {}))
            self.first_run = False

    def __contains__(self, key_h: str) -> bool:
        return key_h in self.seen or key_h in self.pending

    def contains(self, key) -> bool:
        """Delivered by an earlier run. Rows from the current run are the de-duplicator's job."""
        return key_hash(key) in self.seen

    def add(self, key) -> None:
        h = key_hash(key)
        if h not in self.seen:
            self.pending[h] = datetime.now(UTC).strftime("%Y-%m-%d")

    def save(self) -> Path:
        """Commit pending keys, drop keys older than keep_days, write atomically."""
        self.seen.update(self.pending)
        self.pending = {}
        cutoff = (datetime.now(UTC) - timedelta(days=self.keep_days)).strftime("%Y-%m-%d")
        self.seen = {k: d for k, d in self.seen.items() if d >= cutoff}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "version": 1,
            "job": self.job_desc,
            "updated": datetime.now(UTC).isoformat(timespec="seconds"),
            "count": len(self.seen),
            "seen": self.seen,
        }
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=".tmp-", suffix=".json")
        with os.fdopen(fd, "w") as fh:
            json.dump(data, fh, indent=0, sort_keys=True)
        os.replace(tmp, self.path)
        return self.path
