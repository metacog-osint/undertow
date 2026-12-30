"""Meta lane: github.com/meta/threat-research (MIT licence).

Reads the README's "Published Threat Indicators" table (period, title, origin, targets, link) and each network's
Markdown file. Keeps per network: title, period, origin, targets, the counts Meta states (accounts, Pages, Groups and
the followers of each), Meta's network summary (first paragraphs, scrubbed, quoted under the MIT licence with its
notice), and the indicator COUNT by type. The indicator values themselves (domains, account URLs) are never kept: the
table is read only to count its rows.

Meta gives one number of followers per audience (the Pages, the Groups, the Instagram accounts). Each is kept, and they
are never added up, because the same people can be in more than one audience. A file that states several removals gives
figures per campaign, and those stay apart as `campaign_counts`.

The organisations Meta names are kept by hand in config/register/meta-organisations.json, each with Meta's words: no
rule can tell from prose who ran a network and who is only mentioned. Targets come from the README's Targets column, and
a row of config/register/targets.json adds the countries that only the file's text states.

The date Meta added each file comes from one call to the GitHub commits API (commit messages read
"Add threat indicators: <file>"); without it the item carries the period only.
"""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

from . import disarm, text
from .targets import READERS

ORGANISATIONS = Path(__file__).resolve().parents[1] / "config" / "register" / "meta-organisations.json"
REPO = "meta/threat-research"
README_URL = f"https://raw.githubusercontent.com/{REPO}/main/README.md"
RAW_URL = f"https://raw.githubusercontent.com/{REPO}/main/indicators/{{file}}"
COMMITS_URL = f"https://api.github.com/repos/{REPO}/commits?per_page=100"
PAGE_URL = f"https://github.com/{REPO}/blob/main/indicators/{{file}}"
REPORTS_URL = "https://transparency.meta.com/metasecurity/threat-reporting/"
LICENCE = "MIT (Meta threat-research repository)"
MIT_NOTICE = ("Network summary: Copyright (c) Meta Platforms, Inc. and affiliates, from github.com/meta/threat-research, "
              "MIT License. Quoted with names, links and handles withheld by Undertow.")
SUMMARY_CHARS = 1400

ROW_RE = re.compile(r"^\|\s*(?P<period>H[12] \d{4})\s*\|\s*\[(?P<title>[^\]]+)\]\((?P<link>[^)]+)\)\s*\|"
                    r"\s*(?P<origin>[^|]*)\|\s*(?P<targets>[^|]*)\|\s*$")
COUNT_RE = re.compile(r"(?P<n>\d[\d,]*)\s+(?P<platform>Facebook|Instagram|Threads)?\s*(?P<kind>accounts?|Pages?|Groups?|events?)\b",
                      re.I)
FOLLOW_RE = re.compile(r"\b(?P<n>\d[\d,.]*(?:\s*(?:million|thousand))?) (?:accounts|people) (?:followed|joined) "
                       r"(?:one or more of these|these|this) (?P<what>(?:(?:Facebook|Instagram|Threads) )?"
                       r"(?:account|Page|Group))s?\b", re.I)
REMOVED_RE = re.compile(r"\b(?:removed|actioned|disrupted|took down)\b", re.I)
ORIGIN_RE = re.compile(r"(?:originat\w+ (?:in|from)(?: and targeting)?|operated from|based in) (?P<place>[A-Z][^,.;]*?)"
                       r"(?= and (?:primarily )?target| that target| targeting|[,.;])")


def parse_readme(md: str) -> list[dict]:
    rows = []
    for line in md.splitlines():
        m = ROW_RE.match(line.strip())
        if not m:
            continue
        link = m.group("link").strip()
        file = link.rsplit("/", 1)[-1]
        if not file.endswith(".md"):
            continue
        rows.append({"period": m.group("period"), "title": m.group("title").strip(), "file": file,
                     "origin_text": m.group("origin").strip(), "targets_text": m.group("targets").strip()})
    return rows


def parse_commit_dates(body: bytes) -> dict[str, str]:
    """file name -> date Meta added it, from commit messages 'Add threat indicators: <file>'. Oldest wins."""
    out = {}
    for c in json.loads(body):
        msg = (c.get("commit") or {}).get("message") or ""
        when = ((c.get("commit") or {}).get("committer") or {}).get("date")
        m = re.match(r"Add threat indicators:\s*(\S+\.md)", msg)
        if m and when:
            out[m.group(1)] = when if m.group(1) not in out else min(out[m.group(1)], when)
    return out


def _section(md: str, start: str, stop: str = r"^## ") -> str:
    m = re.search(start, md, re.M)
    if not m:
        return ""
    rest = md[m.end():]
    n = re.search(stop, rest, re.M)
    return rest[: n.start()] if n else rest


def _number(s: str) -> int:
    mult = 1_000_000 if "million" in s.lower() else 1000 if "thousand" in s.lower() else 1
    return round(float(re.sub(r"[^\d.]", "", s.replace(",", "")).rstrip(".")) * mult)


def removals(paragraphs: list[str]) -> list[dict[str, int]]:
    """The figures of each removal the text states, in its order: the accounts, Pages and Groups Meta says it removed,
    and one number per audience of the accounts that followed them ("page_followers"). A paragraph states one removal at
    most, and followers given in a paragraph of their own belong to the removal before it."""
    out: list[dict[str, int]] = [{}]
    for p in paragraphs:
        removed: dict[str, int] = {}
        followers: dict[str, int] = {}
        for s in re.split(r"(?<=[.!?])\s+", p):
            for m in FOLLOW_RE.finditer(s):
                followers[re.sub(r"\W+", "_", m["what"].lower()) + "_followers"] = _number(m["n"])
            if REMOVED_RE.search(s):
                for m in COUNT_RE.finditer(FOLLOW_RE.sub("", s)):
                    key = "_".join(x.lower() for x in (m["platform"], m["kind"].rstrip("s")) if x) + "s"
                    removed[key] = removed.get(key, 0) + int(m["n"].replace(",", ""))
        if removed:
            out.append(removed)
        out[-1].update(followers)
    return [x for x in out if x]


def parse_network(md: str) -> dict:
    """Facts from one network file. Indicator values are counted, never returned. `counts` holds the figures of a file
    that states one removal; one that states several has them in `campaigns`, and no count of its own."""
    summary_md = _section(md, r"^## .*Network Summary\s*$")
    paras = [p.strip() for p in re.split(r"\n\s*\n", summary_md)
             if p.strip() and not p.strip().startswith("#")]
    ioc_md = _section(md, r"^## Indicators of Compromise\s*$")
    by_type: dict[str, int] = {}
    for line in ioc_md.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.strip().startswith("|") else []
        if len(cells) < 2 or cells[0].lower() in ("indicator type", "") or set(cells[0]) <= set(":- "):
            continue
        kind = re.sub(r"[^a-z0-9]+", "_", cells[0].lower()).strip("_")
        by_type[kind] = by_type.get(kind, 0) + 1
    # Every paragraph is read for the figures, also one that stands directly under a heading.
    found = removals([re.sub(r"^#+ .*(?:\n|$)", "", p.strip()) for p in re.split(r"\n\s*\n", summary_md)])
    om = ORIGIN_RE.search(paras[0] if paras else "")
    return {"paragraphs": paras, "indicators_by_type": by_type, "indicator_count": sum(by_type.values()),
            "counts": found[0] if len(found) == 1 else {}, "campaigns": found if len(found) > 1 else [],
            "origin_wording": om.group(0) if om else None}


# ---- the organisations Meta names (config/register/meta-organisations.json) ----------------------------------------

ROW_FIELDS = {"key", "file", "orgs", "linked_orgs", "reviewed_by", "reviewed_at"}
ORG_FIELDS = {"name", "type", "country", "wording"}


def load_organisations(path: Path = ORGANISATIONS) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def check_organisations(reg: dict | None = None) -> list[str]:
    """Refuse a row that names no file or no organisation, an organisation without Meta's words or with a link, handle,
    domain or person's name in them, a country that is not an ISO code, one organisation as both operator and linked, or
    a bad reader or date."""
    from tic_doctrine import geo
    errs, seen = [], set()
    for r in (load_organisations() if reg is None else reg).get("operations") or []:
        key = r.get("key")
        if set(r) - ROW_FIELDS:
            errs.append(f"{key}: unknown fields {sorted(set(r) - ROW_FIELDS)}")
        if not str(r.get("file", "")).endswith(".md") or key != f"meta:{str(r.get('file'))[:-3]}":
            errs.append(f"{key}: key and file do not name the same network file")
        if key in seen:
            errs.append(f"{key}: entered twice")
        seen.add(key)
        orgs, linked = r.get("orgs") or [], r.get("linked_orgs") or []
        if not orgs + linked:
            errs.append(f"{key}: no organisation")
        if {g.get("name") for g in orgs} & {g.get("name") for g in linked}:
            errs.append(f"{key}: one organisation as operator and as linked")
        for g in orgs + linked:
            at = f"{key} {g.get('name')}"
            if set(g) - ORG_FIELDS:
                errs.append(f"{at}: unknown fields {sorted(set(g) - ORG_FIELDS)}")
            if not g.get("name") or not g.get("type") or not g.get("wording"):
                errs.append(f"{at}: needs a name, a type and Meta's words")
            if text.scrub(g.get("wording"), allow=[g.get("name") or ""])[1]:
                errs.append(f"{at}: a link, handle, domain or person's name in Meta's words")
            if "country" in g and not (re.fullmatch(r"[A-Z]{2}", str(g["country"])) and geo.name(g["country"])):
                errs.append(f"{at}: country is not an ISO code")
        if r.get("reviewed_by") not in READERS:
            errs.append(f"{key}: reviewed_by must be one of {sorted(READERS)}")
        try:
            date.fromisoformat(r.get("reviewed_at") or "")
        except ValueError:
            errs.append(f"{key}: reviewed_at is not an ISO date")
    return errs


def _split_places(s: str) -> tuple[list[str], list[str]]:
    return text.countries_in(s), text.regions_in(s)


def build_records(rows: list[dict], networks: dict[str, dict], added: dict[str, str],
                  organisations: dict | None = None) -> list[dict]:
    named = {r["key"]: r for r in (load_organisations() if organisations is None else organisations)["operations"]}
    out = []
    for r in rows:
        net = networks.get(r["file"])
        if net is None:
            continue
        title, w1 = text.scrub(r["title"])
        origin_cc, _ = _split_places(r["origin_text"])
        targets, regions = _split_places(r["targets_text"])
        kept, withheld, size = [], w1, 0
        for p in net["paragraphs"]:
            if size >= SUMMARY_CHARS:
                break
            t, w = text.scrub(p)
            withheld += w
            if size + len(t) > SUMMARY_CHARS and kept:
                break
            kept.append(t)
            size += len(t)
        all_sentences = []
        for p in net["paragraphs"]:
            t, _ = text.scrub(p)
            all_sentences += re.split(r"(?<=[.!?])\s+", t)
        wording = net["origin_wording"]
        if wording:
            wording, w = text.scrub(wording)
            withheld += w
        full = " ".join(net["paragraphs"])
        level = "moderate"
        if re.search(r"\b(very )?high confidence\b", full, re.I):
            level = "high"
        row = named.get(f"meta:{r['file'][:-3]}") or {}
        orgs = [dict(g) for g in row.get("orgs") or []]
        for oid in text.named_operations(full + " " + r["title"]):
            for o in text.operations():
                if o["id"] == oid:
                    for org in o.get("orgs") or []:
                        if ("meta" in org.get("named_by", []) and org["name"] in full
                                and org["name"] not in [g["name"] for g in orgs]):
                            orgs.append({"name": org["name"], "country": org.get("country")})
        if orgs:
            level = "high"   # Meta names the organisation it holds responsible (doctrine/confidence-mapping.md)
        platforms = [p for p in ("Facebook", "Instagram", "Threads", "WhatsApp", "TikTok", "X", "Telegram", "YouTube")
                     if re.search(r"(?<![\w])" + re.escape(p) + r"(?![\w])", full)]
        counts = {**net["counts"], "indicators": net["indicator_count"]}
        out.append({
            "key": f"meta:{r['file'][:-3]}",
            "lane": "meta", "publisher": "meta",
            "disclosure": {"id": f"meta:{r['period'].replace(' ', '-').lower()}",
                           "title": f"Meta Adversarial Threat Report {r['period']}", "url": REPORTS_URL},
            "title": title,
            "operation_name": None,
            "named_operations": text.named_operations(full + " " + r["title"]),
            "period": r["period"],
            "disclosed_at": added.get(r["file"]),
            "origin": origin_cc, "origin_text": r["origin_text"], "origin_wording": wording,
            "origin_level": level,
            "alignment": [],
            "targets": targets, "target_regions": regions, "target_text": r["targets_text"],
            "countries_named": [],
            "platforms": platforms,
            "counts": counts,
            **({"campaign_counts": net["campaigns"]} if net["campaigns"] else {}),
            "indicators_by_type": net["indicators_by_type"],
            "summary": " ".join(kept) or None,
            "summary_note": MIT_NOTICE if kept else None,
            "orgs": orgs,
            **({"linked_orgs": [dict(g) for g in row["linked_orgs"]]} if row.get("linked_orgs") else {}),
            "url": PAGE_URL.format(file=r["file"]),
            "withheld": withheld,
            "disarm": disarm.map_text(all_sentences),
        })
    return out
