"""Anthropic lane: influence operations in Anthropic's threat reports, from a register read once.

Anthropic publishes its cases of misuse in occasional reports and posts. The influence operations in them are entered
in config/register/anthropic.json, each cited to its report and, where the report has a PDF, to its page. Cases of
fraud, malware, surveillance and other misuse are outside Undertow and are listed in the register's `left_out`.

Nothing is fetched: Anthropic's Consumer Terms bar crawling and scraping of its Services, which they define to include
associated websites, and do not say whether anthropic.com is one of them (the register quotes the words). So a new
report enters when its cases are added to the register, and the lane's status says when the register was last read
against Anthropic's list. `reviewed_by` says who read the rows, as in the EEAS register.

Anthropic rates most cases on the Breakout Scale; the category is kept as Anthropic's rating of reach, not Undertow's.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import disarm, text

ROOT = Path(__file__).resolve().parents[1]
REGISTER = ROOT / "config" / "register" / "anthropic.json"
HOST = "https://www.anthropic.com/"
LEVELS = ("high", "moderate", "none")
CC = re.compile(r"^[A-Z]{2}$")
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def load_register(path: Path = REGISTER) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def check_register(reg: dict) -> list[str]:
    """Refuse a row that cites no known report, states an origin without a level (or the reverse), or carries a
    handle, link or domain."""
    errs, seen = [], set()
    reports = {r["id"]: r for r in reg.get("reports") or []}
    for r in reports.values():
        if not r["url"].startswith(HOST) or not DAY.match(r["published"]) or not DAY.match(r["read_on"]):
            errs.append(f"{r['id']}: needs an anthropic.com address, a published date and a read_on date")
    for o in reg.get("operations") or []:
        where = f"{o.get('report')} {o.get('id')}"
        if o.get("report") not in reports:
            errs.append(f"{where}: unknown report")
        if where in seen:
            errs.append(f"{where}: entered twice")
        seen.add(where)
        if o.get("origin_level") not in LEVELS or bool(o.get("origin")) != (o.get("origin_level") != "none"):
            errs.append(f"{where}: origin and origin_level disagree")
        codes = (o.get("origin") or []) + (o.get("targets") or []) + (o.get("countries_named") or [])
        if not all(CC.match(c) for c in codes):
            errs.append(f"{where}: countries must be ISO codes")
        if o.get("breakout_category") not in (None, 1, 2, 3, 4, 5, 6):
            errs.append(f"{where}: breakout_category must be 1 to 6")
        if not o.get("attribution_wording") or not o.get("behaviours"):
            errs.append(f"{where}: needs the report's attribution wording and at least one behaviour")
        quotes = [o.get("title"), o.get("attribution_wording"), o.get("target_text"), o.get("counts_wording")]
        quotes += [b["text"] for b in o.get("behaviours") or []] + [g["wording"] for g in o.get("linked_orgs") or []]
        for q in quotes:
            if q and text.withhold_links(q)[1]:
                errs.append(f"{where}: a link, handle or domain in {q[:40]!r}")
    return errs


def build_records(reg: dict) -> list[dict]:
    reports = {r["id"]: r for r in reg["reports"]}
    out = []
    for o in reg["operations"]:
        rep = reports[o["report"]]
        names = [g["name"] for g in (o.get("orgs") or []) + (o.get("linked_orgs") or [])]
        names += o.get("allow") or []       # places and parties the row names, never a person
        withheld = 0

        def clean(s):
            nonlocal withheld
            t, w = text.scrub(s, allow=names)
            withheld += w
            return t

        behaviours = [{"text": clean(b["text"]), **({"page": b["page"]} if b.get("page") else {})}
                      for b in o["behaviours"]]
        maps = disarm.map_text([b["text"] for b in behaviours])
        for m in maps:
            page = next((b.get("page") for b in behaviours if m["phrase"] in b["text"]), None)
            if page:
                m["page"] = page
        linked = [{k: v for k, v in (("name", g["name"]), ("type", g.get("type") or "company"),
                                     ("country", g.get("country")), ("wording", clean(g["wording"])),
                                     ("page", g.get("page"))) if v is not None} for g in o.get("linked_orgs") or []]
        out.append({
            "key": f"anthropic:{rep['short']}:{o['id']}", "lane": "anthropic", "publisher": "anthropic",
            "disclosure": {"id": rep["id"], "title": rep["title"], "url": rep["url"]},
            "title": f"Anthropic: {o['title']}",
            "operation_name": o.get("name"),
            "named_operations": [o["name"].lower()] if o.get("name") else [],
            "period": None,                 # the reports date the disruption loosely, so the item's time is the report's
            "disclosed_at": f"{rep['published']}T00:00:00Z",
            "disclosed_precision": "day",
            "origin": o["origin"], "origin_text": o.get("origin_basis"),
            "origin_wording": clean(o["attribution_wording"]), "origin_level": o["origin_level"],
            "alignment": [],
            "targets": o.get("targets") or [], "target_regions": o.get("target_regions") or [],
            "target_text": clean(o.get("target_text")) or None,
            "countries_named": o.get("countries_named") or [],
            "platforms": o.get("platforms") or [],
            "counts": o.get("counts") or {},
            "counts_wording": clean(o.get("counts_wording")) or None,
            "breakout_category": o.get("breakout_category"),
            "behaviours": behaviours,
            "summary": None, "summary_note": None,
            "orgs": o.get("orgs") or [],
            "linked_orgs": linked,
            "url": rep["url"],
            "page": o.get("page"),
            "register": {"file": "config/register/anthropic.json", "entered_by": reg["entered_by"],
                         "entered_at": reg["entered_at"], "checked_by": reg.get("checked_by"),
                         "reviewed_by": reg.get("reviewed_by")},
            "withheld": withheld,
            "disarm": maps,
        })
    return out
