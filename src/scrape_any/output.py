"""Writers: json, jsonl, csv, md, text, and an llms.txt pack. Each takes the rows a run produced."""

from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path
from typing import IO
from urllib.parse import urlparse

FORMATS = ("json", "jsonl", "csv", "md", "text", "llms")
HEAVY = {"text", "markdown", "jsonld", "tables", "links", "images", "h2", "api"}


def public(row: dict) -> dict:
    return {k: v for k, v in row.items() if not k.startswith("_")}


def _cell(v) -> str:
    if isinstance(v, dict):
        return "; ".join(f"{k}: {', '.join(map(str, x)) if isinstance(x, list) else x}" for k, x in v.items())
    if isinstance(v, list):
        return "; ".join(map(str, v))
    return "" if v is None else str(v)


def flat(row: dict) -> dict:
    out = {}
    for k, v in public(row).items():
        if k in HEAVY and row.get("_kind") == "page":
            if k in ("links", "images", "tables", "api"):
                out[f"{k}_count"] = len(v)
            continue
        out[k] = _cell(v)
    return out


def write_csv(rows: list[dict], fh: IO[str]) -> None:
    flat_rows = [flat(r) for r in rows]
    cols: list[str] = []
    for r in flat_rows:
        cols += [k for k in r if k not in cols]
    w = csv.DictWriter(fh, fieldnames=cols or ["source_url"], extrasaction="ignore")
    w.writeheader()
    w.writerows(flat_rows)


def render_md(row: dict) -> str:
    if row.get("_kind") == "page":
        body = row.get("markdown") or row.get("text", "")
        return f"<!-- source: {row['url']} -->\n# {row.get('title') or row['url']}\n\n{body}\n"
    return (
        "- " + " | ".join(f"**{k}**: {_cell(v)}" for k, v in public(row).items() if k != "source_url") + "\n"
    )


def render_text(row: dict) -> str:
    if row.get("_kind") == "page":
        return row.get("text", "") + "\n"
    return "\t".join(_cell(v) for k, v in public(row).items() if k != "source_url") + "\n"


def slug(url: str) -> str:
    p = urlparse(url)
    s = re.sub(r"[^A-Za-z0-9]+", "-", p.netloc + p.path + ("-" + p.query if p.query else "")).strip("-")
    return (s[:140] or "page").lower()


def llms_pack(rows: list[dict], out_dir: Path) -> list[Path]:
    """Write llms.txt (site map in the llmstxt.org format) and llms-full.txt (every page's Markdown)."""
    pages = [r for r in rows if r.get("_kind") == "page"]
    out_dir.mkdir(parents=True, exist_ok=True)
    if not pages:
        raise ValueError("llms format needs page rows (do not combine it with --item/--select/--contacts)")
    site = urlparse(pages[0]["url"]).netloc
    head = pages[0]
    lines = [f"# {head.get('title') or site}", ""]
    if head.get("description"):
        lines += [f"> {head['description']}", ""]
    sections: dict[str, list[dict]] = {}
    for p in pages:
        seg = urlparse(p["url"]).path.strip("/").split("/")[0] or "Home"
        sections.setdefault(seg.replace("-", " ").title(), []).append(p)
    for name, ps in sections.items():
        lines += [f"## {name}", ""]
        for p in ps:
            desc = f": {p['description']}" if p.get("description") else ""
            lines.append(f"- [{p.get('title') or p['url']}]({p['url']}){desc}")
        lines.append("")
    full = []
    for p in pages:
        full.append(
            f"# {p.get('title') or p['url']}\n\nSource: {p['url']}\n\n{p.get('markdown') or p.get('text', '')}\n"
        )
    a, b = out_dir / "llms.txt", out_dir / "llms-full.txt"
    a.write_text("\n".join(lines).rstrip() + "\n")
    b.write_text("\n---\n\n".join(full))
    return [a, b]


def write(rows: list[dict], fmt: str, out: str | None) -> list[Path]:
    """Write all rows. ``out`` ending in '/' means one file per page (md/text/json) or the llms pack folder."""
    if fmt not in FORMATS:
        raise ValueError(f"unknown format {fmt!r}; choose from {', '.join(FORMATS)}")
    if fmt == "llms":
        return llms_pack(rows, Path(out or "llms-pack"))
    if out and out.endswith("/") and fmt in ("md", "text", "json"):
        d = Path(out)
        d.mkdir(parents=True, exist_ok=True)
        paths = []
        ext = {"md": "md", "text": "txt", "json": "json"}[fmt]
        for i, r in enumerate(rows):
            name = slug(r.get("url") or r.get("source_url") or f"row-{i}")
            p = d / f"{name}.{ext}"
            if p.exists() and r.get("_kind") != "page":
                p = d / f"{name}-{i}.{ext}"
            body = (
                render_md(r)
                if fmt == "md"
                else render_text(r)
                if fmt == "text"
                else json.dumps(public(r), ensure_ascii=False, indent=2) + "\n"
            )
            p.write_text(body)
            paths.append(p)
        return paths

    fh = open(out, "w", newline="", encoding="utf-8") if out else sys.stdout
    try:
        if fmt == "csv":
            write_csv(rows, fh)
        elif fmt == "jsonl":
            for r in rows:
                fh.write(json.dumps(public(r), ensure_ascii=False) + "\n")
        elif fmt == "json":
            data = [public(r) for r in rows]
            fh.write(
                json.dumps(
                    data[0] if len(data) == 1 and data[0].get("url") else data, ensure_ascii=False, indent=2
                )
                + "\n"
            )
        elif fmt == "md":
            fh.write("\n".join(render_md(r) for r in rows))
        elif fmt == "text":
            fh.write("".join(render_text(r) for r in rows))
    finally:
        if out:
            fh.close()
    return [Path(out)] if out else []
