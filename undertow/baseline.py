"""Baseline per layer (19 Nov 2026). Described, never rated.

1. Dismantled (platform takedowns): items per period by publisher and stated origin, each publisher against its own
   trailing 8 periods, publishers kept apart. Each publisher at its own grain: Google per quarterly bulletin, Meta
   and TikTok per report (about half-yearly), OpenAI per calendar quarter of its posts, Anthropic per report or post. OpenAI's lane reads its whole
   news feed (back to 2015), so a calendar quarter with no influence-operation post is a count of 0, not a gap: its
   series has every quarter from its first post to the last quarter that ended before the feed was last read, zeros
   marked `source` "no posts" (NO_POSTS). Google, Meta and TikTok get no zeros: a period exists only where a
   bulletin or report was published (a Google bulletin not yet out is not a count of 0). This is the only layer that
   may later carry tier "anomaly", worded as unusual enforcement against that publisher's own record, never as
   activity level. Rule (RULE): a period with 8 earlier periods (`ready`) whose count is outside the range of those
   8 (`outside`: "above" or "below") is outside the publisher's own record; feed.enforcement_features makes one item
   per such period. The item is tier "anomaly" only while the rule puts no more than 5% of that publisher's rated
   periods outside (`flag_rate`, the feed contract's cap for a series); otherwise it is routine. With 8 exchangeable
   earlier periods a range rule puts about 2 in 9 periods outside with no change at all, so it takes at least 20
   rated periods before a single flag can stay within 5%. A period still being filled (`closed` false) is never
   rated "below", since its count can still grow; "above" can only stay true. The takedown items stay routine.
2. Ongoing (named operations): persistence per operation: distinct disclosures and reports, publishers acting,
   last sighting, months since; state "active" or "quiet" at the reported-activity items' own window
   (activity.QUIET_DAYS, 180 days), never "ended".
3. Emerging: the watch register's closing (UT-IND-3, UT-IND-4) stays in analysis/activity; nothing here.
Across layers: a half-year technique mix from the DISARM rules (share of platform items each technique was mapped
on). No warning tier anywhere.

Google's bulletins before the lane's first quarter (TAG Bulletin pages, Q1 2024 to Q4 2025) enter as a counts-only
register, `config/register/google-tag-2024-2025.json`, written on the laptop by `tools/undertow.py tagbackfill`:
per entry the month, the linked-to country code and asset counts; no bulletin text.

So Google's record joins two bulletins. An entry means the same in both, but the newer one names the country a campaign
is linked to less often. Each Google period therefore also carries how many of its entries name that country (`named`),
the range of that number over its previous 8 periods (`named_trailing`) and whether the period would be outside it
(`named_outside`), and the layer's `series` says where the two join. The rule and its marks use every entry, as for the
other publishers.
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from .activity import QUIET_DAYS, state as activity_state
from .google import LEVEL, MODIFIED_RE

ROOT = Path(__file__).resolve().parents[1]
REGISTER = ROOT / "config" / "register" / "google-tag-2024-2025.json"
TAG_URL = "https://blog.google/threat-analysis-group/tag-bulletin-q{q}-{y}/"
TAG_QUARTERS = [(y, q) for y in (2024, 2025) for q in (1, 2, 3, 4)]
TRAILING = 8
PLATFORMS = ("meta", "google", "openai", "anthropic", "tiktok")
GRAIN = {"google": "bulletin (quarter)", "meta": "report", "tiktok": "report", "openai": "calendar quarter",
         "anthropic": "report or post"}
ZERO_FILL = ("openai",)   # a calendar quarter of a feed read whole: a quarter with no posts counts 0
NO_POSTS = "no posts"
TAG_SOURCE = "TAG register (counts)"    # the `source` of a Google period counted from the register
ENTRY_FIELDS = {"key", "month", "origin", "wording", "assets", "ongoing"}
PAGE_FIELDS = {"year", "quarter", "url", "published", "updated", "updated_note", "sha256", "entries", "unparsed"}


# ---- the TAG register (laptop: tagbackfill) ----------------------------------------------------------------------

def page_entry(parsed: dict, body: bytes, sha256: str) -> dict:
    """Counts-only register row for one parsed TAG bulletin page (google.parse_page output). `published` is the
    publication date in the page's metadata, `updated` the date its text gives for the last update. A date before the
    quarter began is a slip: the first is left out, the second gives way to the metadata's dateModified. An entry has
    a `wording` where the bulletin says something else than "linked to" its country."""
    y, q = parsed["year"], parsed["quarter"]
    updated, note = parsed["updated"], None
    q_start = date(y, 3 * (q - 1) + 1, 1).isoformat()
    published = parsed.get("published")
    if published and published < q_start:
        published = None
    if updated is None or updated < q_start:
        m = MODIFIED_RE.search(body.decode("utf-8", errors="replace"))
        note = (f"the page's 'last updated' date ({updated}) falls before the quarter; date from the page's "
                f"dateModified") if m else None
        updated = m.group(1) if m else updated
    return {"year": y, "quarter": q, "url": TAG_URL.format(q=q, y=y), "published": published, "updated": updated,
            "updated_note": note, "sha256": sha256, "unparsed": len(parsed["unparsed"]),
            "entries": [{"key": e["key"], "month": e["month"], "origin": list(e["origin"]),
                         **({"wording": e["wording"]} if e.get("wording") not in (None, "linked to") else {}),
                         "assets": dict(e["assets"]), "ongoing": bool(e["ongoing"])} for e in parsed["entries"]]}


def load_register(path: Path = REGISTER) -> dict:
    if not path.exists():
        return {"pages": []}
    return json.loads(path.read_text(encoding="utf-8"))


def check_register(reg: dict) -> list[str]:
    """Counts only: refuse any field that could carry Google's text."""
    errs = []
    for pg in reg.get("pages") or []:
        extra = set(pg) - PAGE_FIELDS
        if extra:
            errs.append(f"TAG register Q{pg.get('quarter')} {pg.get('year')}: unexpected fields {sorted(extra)}")
        if not str(pg.get("url", "")).startswith("https://blog.google/threat-analysis-group/tag-bulletin-"):
            errs.append(f"TAG register Q{pg.get('quarter')} {pg.get('year')}: url not a TAG bulletin page")
        for e in pg.get("entries") or []:
            if set(e) - ENTRY_FIELDS:
                errs.append(f"TAG register {e.get('key')}: unexpected fields {sorted(set(e) - ENTRY_FIELDS)}")
            if not all(isinstance(c, str) and len(c) == 2 and c.isupper() for c in e.get("origin") or []):
                errs.append(f"TAG register {e.get('key')}: origin must be ISO country codes")
            if "wording" in e and e["wording"] not in LEVEL:
                errs.append(f"TAG register {e.get('key')}: wording must be one of {sorted(LEVEL)}")
            if not all(isinstance(v, int) for v in (e.get("assets") or {}).values()):
                errs.append(f"TAG register {e.get('key')}: assets must be counts")
    return errs


# ---- layer 1: dismantled -------------------------------------------------------------------------------------------

def _quarter(iso: str) -> str:
    return f"{iso[:4]}-Q{(int(iso[5:7]) - 1) // 3 + 1}"


def _period(r: dict) -> tuple[str, str] | None:
    """(sort key, label) of the publisher's own period for a platform record."""
    pub, did = r["publisher"], (r.get("disclosure") or {}).get("id", "")
    if pub == "google":
        m = re.match(r"google:(\d{4})-q([1-4])$", did)
        return (f"{m.group(1)}-Q{m.group(2)}", f"Q{m.group(2)} {m.group(1)} bulletin") if m else None
    if pub == "meta":
        m = re.match(r"meta:(h|q)([1-4])-(\d{4})$", did)
        return (f"{m.group(3)}-{m.group(1).upper()}{m.group(2)}", f"{m.group(1).upper()}{m.group(2)} {m.group(3)} report") if m else None
    if pub == "tiktok":
        m = re.match(r"tiktok:report-(\d+)$", did)
        return (f"{int(m.group(1)):03d}", f"report {m.group(1)}") if m else None
    if pub == "openai" and r.get("disclosed_at"):
        q = _quarter(r["disclosed_at"])
        return (q, q)
    if pub == "anthropic" and r.get("disclosed_at"):
        d = r["disclosed_at"][:10]
        return (d, f"published {d}")
    return None


FLAG_RATE_CAP = 0.05   # the feed contract's cap for a series (tic_doctrine.contract.FLAG_RATE_CAP; a test holds it)
RULE = ("a publisher's period whose count is outside the range of its own trailing 8 periods is outside that "
        "publisher's own record, never a reading of activity level. It is rated unusual enforcement (tier anomaly) "
        "only while the rule puts no more than 5% of that publisher's rated periods outside their range; otherwise "
        "the item is routine. A period still being filled is never rated below its range.")


def _quarter_end(key: str) -> date | None:
    m = re.match(r"(\d{4})-Q([1-4])$", key)
    if not m:
        return None
    return date(int(m.group(1)), *{"1": (3, 31), "2": (6, 30), "3": (9, 30), "4": (12, 31)}[m.group(2)])


def _closed(pub: str, key: str, dated: str | None, later: bool, today: date) -> bool:
    """Whether a period can no longer gain items. A later period closes any period. Without one: an OpenAI calendar
    quarter is closed once it has ended; a Google bulletin once its quarter has ended and the page was published or
    last changed on or after the quarter's last day (`dated`, from the page's metadata: Google has published a
    bulletin inside its quarter and added entries later); a Meta or TikTok report only when a later report exists
    (Meta adds network files to a report through its period). The "last updated" date a bulletin prints is not used:
    in 2026 two bulletins print the quarter's last day, whatever day the page was written."""
    if later or pub == "anthropic":     # a dated report or post is whole when it is published
        return True
    end = _quarter_end(key) if pub in ("google", "openai") else None
    if end is None or today <= end:
        return False
    return pub == "openai" or bool(dated and dated[:10] >= end.isoformat())


def _next_quarter(key: str) -> str:
    y, q = int(key[:4]), int(key[-1])
    return f"{y + 1}-Q1" if q == 4 else f"{y}-Q{q + 1}"


def _against(count: int, before: list[int], closed: bool) -> tuple[dict, str | None]:
    """The range of the counts of the periods before (`before`, up to 8 of them) and the rule's mark for `count`
    against it: "above", "below" or None. A count only grows, so "above" holds on an open period too."""
    outside = None
    if len(before) >= TRAILING:
        if count > max(before):
            outside = "above"
        elif closed and count < min(before):
            outside = "below"
    return {"periods": len(before), "min": min(before, default=None), "max": max(before, default=None),
            "mean": round(sum(before) / len(before), 1) if before else None}, outside


def _named(period: dict) -> int:
    """How many of a period's entries name the country the campaign is linked to: all but those counted under "none"."""
    return period["items"] - period["origin"].get("none", 0)


def google_series(periods: list[dict]) -> dict | None:
    """Where Google's record joins its two bulletins, and how often each names the country a campaign is linked to: the
    last year of the older one against every period of the newer one. None while the record holds only one of them."""
    older = [p for p in periods if p["source"] == TAG_SOURCE]
    newer = [p for p in periods if p["source"] != TAG_SOURCE]
    if not older or not newer:
        return None

    def label(p):
        return f"Q{p['key'][-1]} {p['key'][:4]}"

    def missing(ps):
        return sum(p["items"] - p["named"] for p in ps), sum(p["items"] for p in ps)

    def of(n, total):
        return f"{n or 'none'} of the {total} entries"
    year = older[-1]["key"][:4]
    was, now = missing([p for p in older if p["key"].startswith(year)]), missing(newer)
    less_often = now[0] * was[1] > was[0] * now[1]
    return {"joins_at": newer[0]["key"], "older": "TAG Bulletin", "newer": "Influence Operations Bulletin",
            "note": (f"The periods up to {label(older[-1])} come from Google's older TAG Bulletin, and those from "
                     f"{label(newer[0])} on come from its Influence Operations Bulletin. An entry has the same form in both"
                     + (", but Google now names the country a campaign is linked to less often" if less_often else "")
                     + f". That country is missing from {of(*was)} of {year} and from {of(*now)} since.")}


def dismantled(records: list[dict], reg: dict, today: date | None = None,
               read_on: dict[str, date] | None = None) -> dict:
    """`read_on`: the day each lane's source was last read (snapshot lanes' fetched_at; default today). A ZERO_FILL
    publisher's quarters with no posts count 0 only up to the last quarter that ended before that day, so a lane
    showing its last good copy never turns quarters it has not read into zeros. Google's periods also carry the
    entries that name a linked country, against their own trailing range; no mark or rate is taken from them."""
    today = today or date.today()
    rows: dict[str, dict[str, dict]] = {p: {} for p in PLATFORMS}

    def add(pub, key, label, origin, source, *days):
        b = rows[pub].setdefault(key, {"period": label, "items": 0, "origin": Counter(), "source": source,
                                       "dated": None})
        b["items"] += 1
        for c in origin or ["none"]:
            b["origin"][c] += 1
        b["dated"] = max((d[:10] for d in (b["dated"], *days) if d), default=None)

    live_google = {(r.get("disclosure") or {}).get("id") for r in records if r.get("publisher") == "google"}
    for pg in reg.get("pages") or []:
        if f"google:{pg['year']}-q{pg['quarter']}" in live_google:
            continue    # the lane's own reading wins where both exist
        for e in pg["entries"]:
            add("google", f"{pg['year']}-Q{pg['quarter']}", f"Q{pg['quarter']} {pg['year']} bulletin", e["origin"],
                TAG_SOURCE, pg.get("published"), pg.get("updated"))
    for r in records:
        if r.get("publisher") not in PLATFORMS or r.get("lane") != r.get("publisher"):
            continue
        p = _period(r)
        if p:
            add(r["publisher"], p[0], p[1], r.get("origin"), "lane", r.get("disclosed_at"), r.get("page_modified"))
    for pub in ZERO_FILL:
        if not rows[pub]:
            continue
        through = min(today, (read_on or {}).get(pub) or today)
        k = min(rows[pub])
        while _quarter_end(k) < through:
            rows[pub].setdefault(k, {"period": k, "items": 0, "origin": Counter(), "source": NO_POSTS, "dated": None})
            k = _next_quarter(k)
    out = {}
    for pub in PLATFORMS:
        keys = sorted(rows[pub])
        series = []
        for i, k in enumerate(keys):
            b = rows[pub][k]
            before = [rows[pub][x] for x in keys[max(0, i - TRAILING):i]]
            closed = _closed(pub, k, b["dated"], i < len(keys) - 1, today)
            trailing, outside = _against(b["items"], [x["items"] for x in before], closed)
            series.append({"key": k, "period": b["period"], "items": b["items"],
                           "origin": dict(sorted(b["origin"].items(), key=lambda kv: (-kv[1], kv[0]))),
                           "source": b["source"], "trailing": trailing,
                           "ready": len(before) >= TRAILING, "closed": closed, "outside": outside})
            if pub == "google":
                named_trailing, named_outside = _against(_named(b), [_named(x) for x in before], closed)
                series[-1] |= {"named": _named(b), "named_trailing": named_trailing, "named_outside": named_outside}
        # Rated: a ready period that is closed, or open and already above its range.
        rated = [x for x in series if x["ready"] and (x["closed"] or x["outside"])]
        flagged = sum(1 for x in rated if x["outside"])
        rate = round(flagged / len(rated), 3) if rated else None
        out[pub] = {"grain": GRAIN[pub], "periods": series, "rated": len(rated), "outside": flagged,
                    "flag_rate": rate, "flag_rate_cap": FLAG_RATE_CAP,
                    "rated_unusual": rate is not None and flagged > 0 and rate <= FLAG_RATE_CAP}
    out["google"]["series"] = google_series(out["google"]["periods"])
    return out


# ---- layer 2: ongoing ----------------------------------------------------------------------------------------------

def _months_between(a: str, b: date) -> int:
    y, m = int(a[:4]), int(a[5:7])
    return (b.year - y) * 12 + (b.month - m) - (1 if b.day < int(a[8:10]) else 0)


def ongoing(records: list[dict], today: date) -> list[dict]:
    """One row per operation in config/operations.json that any item names. A platform or EEAS item counts as a
    disclosure; a reporter or watch item adds its number of reports (one item per reporter and operation). The last
    sighting's precision says "month" where its publisher gives no day (the date is then the 1st)."""
    ops: dict[str, dict] = defaultdict(lambda: {"disclosures": set(), "reports": 0, "publishers": set(),
                                                "reporters": set(), "last": None, "precision": None})
    for r in records:
        act = r.get("activity") or {}
        when = act.get("last_report") or r.get("disclosed_at")
        platform = r.get("publisher") in PLATFORMS + ("eeas",) and r.get("lane") == r.get("publisher")
        for op in r.get("named_operations") or []:
            o = ops[op]
            if platform:
                o["disclosures"].add(r.get("key"))
                o["publishers"].add(r["publisher"])
            else:
                o["reports"] += int(act.get("reports") or 1)
                o["reporters"].add(act.get("reporter") or r.get("publisher"))
            precision = "month" if r.get("disclosed_precision") == "month" and not act.get("last_report") else "day"
            if when and (o["last"] is None or when[:10] > o["last"] or when[:10] == o["last"] and precision == "day"):
                o["last"], o["precision"] = when[:10], precision
    out = []
    for name, o in sorted(ops.items()):
        months = _months_between(o["last"], today) if o["last"] else None
        out.append({"operation": name, "disclosures": len(o["disclosures"]), "reports": o["reports"],
                    "publishers_acting": sorted(o["publishers"]), "reporters": sorted(o["reporters"]),
                    "last_sighting": o["last"], "last_sighting_precision": o["precision"], "months_since": months,
                    # the same window as the operation's reported-activity items, so the two never disagree
                    "state": activity_state(o["last"], today) if o["last"] else "quiet"})
    return out


# ---- across layers: technique mix ----------------------------------------------------------------------------------

def _half(iso: str) -> str:
    return f"{iso[:4]}-H{1 if int(iso[5:7]) <= 6 else 2}"


def technique_mix(records: list[dict]) -> list[dict]:
    """Per half-year of the publisher's date and per publisher (kept apart: Google's entries state assets and
    stance, rarely behaviours, so pooled shares would mostly measure Google's volume)."""
    by: dict[tuple[str, str], dict] = defaultdict(lambda: {"items": 0, "t": Counter()})
    for r in records:
        if r.get("publisher") not in PLATFORMS + ("eeas",) or r.get("lane") != r.get("publisher"):
            continue
        if not r.get("disclosed_at"):
            continue
        h = by[(_half(r["disclosed_at"]), r["publisher"])]
        h["items"] += 1
        for t in {d["id"] for d in r.get("disarm") or []}:
            h["t"][t] += 1
    return [{"half": k[0], "publisher": k[1], "items": v["items"],
             "techniques": {t: {"items": n, "share": round(n / v["items"], 3)}
                            for t, n in sorted(v["t"].items(), key=lambda kv: (-kv[1], kv[0]))}}
            for k, v in sorted(by.items())]


def build(records: list[dict], today: date, reg: dict | None = None, read_on: dict[str, date] | None = None) -> dict:
    reg = load_register() if reg is None else reg
    return {
        "source": "undertow", "method": "baseline per layer (19 Nov 2026)",
        "note": ("Counts are of what each publisher chose to disclose (its enforcement record), not of influence "
                 "activity. Dismantled only: " + RULE + " No warning tier."),
        "rule": RULE,
        "dismantled": dismantled(records, reg, today, read_on),
        "ongoing": {"quiet_after_days": QUIET_DAYS, "operations": ongoing(records, today)},
        "technique_mix": technique_mix(records),
        "google_tag_register": [{"year": p["year"], "quarter": p["quarter"], "url": p["url"],
                                 "published": p.get("published"), "updated": p["updated"],
                                 "entries": len(p["entries"]), "unparsed": p["unparsed"]}
                                for p in reg.get("pages") or []],
    }
