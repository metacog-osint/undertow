"""TikTok lane: TikTok's reports under the EU Code of Conduct on Disinformation, read from the Code's
Transparency Centre (disinfocode.eu/reports/tiktok/<n>/json). NEVER tiktok.com: TikTok's terms (updated 15 Jul
2026, read 14 Nov 2026) bar automated extraction from its websites without written approval.

Each report is semiannual (report 8 "March 2026", report 9 "September 2026"). Network-level entries sit in three
places, all read here and merged on (origin, accounts, followers):
- Commitment 14, TTP 6 ("Hungary - 107 Accounts; 37,070 Followers. We assess that this network operated from
  Hungary and targeted a Hungarian audience. ..."): the networks that targeted European audiences.
- The crisis chapter ("Network Origin: Ukraine / Description: ... / Accounts Removed: 27 Followers: 60,918").
- The elections chapter ("In February 2026, we disrupted ... operating from Hungary and targeting a Hungarian
  audience, included 107 accounts with 37,070 followers"), which often gives the month. Report 6 words these networks
  in three more ways: with the figures under the description, with the figures in front of it, and with no figure.
A figure or an origin that TikTok leaves out stays missing. A network without its figures in one chapter that another
chapter gives with them is one entry.
The Centre states no terms of use (none found, 14 Nov 2026). The partial list runs 3 to 8 months behind TikTok's
own monthly list; that full list needs TikTok's written approval.
"""
from __future__ import annotations

import html
import json
import re

from . import disarm, text

REPORT_URL = "https://disinfocode.eu/reports/tiktok/{n}/json"
REPORT_PAGE = "https://disinfocode.eu/reports/tiktok/{n}"
KNOWN_REPORTS = [5, 6, 8, 9]    # 7 is not published (404); 5 holds no network entries in its JSON (TTP 6 is in a PDF)
PROBE_AHEAD = 2
LICENCE = "EU Code of Conduct on Disinformation Transparency Centre (TikTok's report); no terms of use stated"
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]

TTP6_RE = re.compile(r"(?m)^(?P<label>[A-Z][\w’' \-]{1,40}?) - (?P<acc>\d[\d,]*) Accounts?; (?P<fol>\d[\d,]*) Followers?\.\s*(?P<desc>[^\n]+)")
CRISIS_RE = re.compile(r"Network Origin: (?P<origin>[^\n]+?)\s*\n\s*(?:\n\s*)*(?:Description: )?(?P<desc>.+?)\s*Accounts (?:Removed|in network): "
                       r"(?P<acc>\d[\d,]*)\s*Followers(?: of network)?: (?P<fol>\d[\d,]*)", re.S)
ELECTION_RE = re.compile(r"(?:assessed to be operating from (?P<origin>[A-Z][\w ]+?) and targeting (?P<target>an? [\w ]+? audiences?|[\w ]+? audiences?)"
                         r", included (?P<acc>\d[\d,]*) accounts with (?P<fol>\d[\d,]*) followers)")
_ASSESS = r"We assess(?:ed)? that this network "
FIGURES_BELOW_RE = re.compile(rf"(?P<desc>{_ASSESS}(?:(?!{_ASSESS}).)+?)\s*Removed accounts in network: "
                              r"(?P<acc>\d[\d,]*)\s*Followers of [Nn]etwork: (?P<fol>\d[\d,]*)", re.S)
FIGURES_IN_FRONT_RE = re.compile(r"(?P<desc>A network of (?P<acc>\d[\d,]*) accounts"
                                 r"(?: that had (?P<fol>\d[\d,]*) cumulative followers [^,\n]+,)?"
                                 r" operat(?:ed|ing) from [^\n]+)")
DESCRIBED_RE = re.compile(rf"(?P<desc>{_ASSESS}[^\n]+)")
# The sentence that opens a group of networks in the elections chapter. It gives the month or does not ("we reported
# removing two CIO networks in 2025"), and it holds until the next one.
LEAD_RE = re.compile(r"(?:\bIn (?P<m>" + "|".join(MONTHS) + r") (?P<y>\d{4}), )?\bwe (?:disrupted|reported removing)\b")
WINDOW_RE = re.compile(r"(?P<m1>January|July) 1\s*-\s*(?P<m2>June|December) 3[01],? (?P<y>\d{4})"
                       r"|Between (?P<m1b>January|July)(?: to | and |\s*-\s*)(?P<m2b>June|December),? (?P<yb>\d{4})")
CRISIS_HEAD_RE = re.compile(r"(War of aggression by Russia on Ukraine|Israel-Hamas Conflict|Iran-Israel)", re.I)


def strip_html(s: str) -> str:
    s = re.sub(r"<(br|p|li|tr|h\d|div)[^>]*>", "\n", s)
    s = re.sub(r"</t[dh]>", " | ", s)
    s = html.unescape(re.sub(r"<[^>]+>", "", s))
    return s.replace(" ", " ").replace("​", "")


def _strings(x):
    if isinstance(x, dict):
        for v in x.values():
            yield from _strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from _strings(v)
    elif isinstance(x, str) and len(x) > 40:
        yield x


def _int(s: str) -> int:
    return int(s.replace(",", ""))


def _origin(label_or_desc: str) -> list[str]:
    m = re.search(r"operat\w+ from ([A-Z][\w ]+?)(?: and|[,.])", label_or_desc)
    if m:
        cc = text.country_code(m.group(1)) or (text.countries_in(m.group(1)) or [None])[0]
        return [cc] if cc else []
    cc = text.country_code(label_or_desc.strip())
    return [cc] if cc else []


# A diaspora is an audience defined by where its members come from, not a place targeted ("targeted the Pakistani and
# Indian diasporas globally"): its countries are named, not targets, and the wording is kept as the audience.
DIASPORA_RE = re.compile(r"\bdiasporas?\b", re.I)
# The diaspora phrase itself: the run of capitalised words, commas, "and" and "or" just before "diaspora(s)", with
# a "the" in front. Only the countries that run names by a demonym are the diaspora's; any other country in the
# wording ("audiences in Germany and the Turkish diaspora") stays a stated target.
DIASPORA_PHRASE_RE = re.compile(r"(?:\bthe\s+)?(?P<run>(?:[A-Z][\w-]*(?:\s*,\s*(?:and\s+|or\s+)?|\s+(?:and|or)\s+|\s+))*"
                                r"[A-Z][\w-]*)\s+diasporas?\b")


def _diaspora_split(where: str, targets: list[str]) -> tuple[list[str], list[str], str] | None:
    """(targets kept, countries named as the diaspora's, audience) for wording that names a diaspora, else None.
    When every target is the diaspora's, the audience is the whole wording after the verb, as before."""
    if not DIASPORA_RE.search(where):
        return None
    diaspora: list[str] = []
    phrases = []
    for m in DIASPORA_PHRASE_RE.finditer(where):
        run = m.group("run")
        names = set(text.countries_in(run, demonyms=False))
        diaspora += [c for c in text.countries_in(run) if c not in names and c not in diaspora]
        phrases.append(m.group(0))
    kept = [c for c in targets if c not in diaspora]
    named = [c for c in targets if c in diaspora]
    if not kept or not phrases:
        return [], list(targets), where.split(" ", 1)[1] if " " in where else where
    return kept, named, "; ".join(phrases)


TARGET_RE = re.compile(r"(?:target(?:ed|ing)|attempted to target) (?P<t>(?:an? |the )?[^.(]+?)(?: audiences?)?"
                       r"(?=\s+in order to\b|\s*\(|\.|,|$)(?:\s*\(|\.|,|$)?")
# A comma ends the wording unless what follows goes on with a list of countries ("targeted audiences in Russia,
# Georgia, Croatia, and Belarus"): each further part, with "and" or "or" allowed in front, must be country names only.
LIST_PART_RE = re.compile(r",\s*(?P<part>[^,.(]+)")


def _only_countries(part: str) -> bool:
    names = re.split(r"\s+(?:and|or)\s+", re.sub(r"^(?:and|or)\s+", "", part.strip()))
    return all(text.country_code(n) for n in names)


def _list_end(desc: str, comma: int) -> int:
    """Where a list of countries that goes on past the comma at `comma` ends (`comma` itself if it does not)."""
    end = comma
    while (m := LIST_PART_RE.match(desc, end)) and _only_countries(m.group("part")):
        end = m.end("part")
    return end


def _target(desc: str) -> tuple[list[str], list[str], str | None]:
    m = TARGET_RE.search(desc)
    if not m:
        return [], [], None
    t, wording = m.group("t"), m.group(0)
    if wording.endswith(","):
        end = _list_end(desc, m.end() - 1)
        if end > m.end() - 1:
            t, wording = desc[m.start("t"):end], desc[m.start():end]
    t = re.sub(r"\b[\w-]+-speaking\b", "", t)
    return text.countries_in(t), text.regions_in(t), wording.rstrip(".,( ")


def parse_report(doc: dict) -> dict:
    """Network entries from one report. Returns {id, name, published, window, entries}."""
    entries: dict[tuple, dict] = {}
    window = None

    def put(origin, acc, fol, **kw):
        # Without both figures the description tells one network from another.
        k = (tuple(origin), acc, fol) if fol is not None else (tuple(origin), acc, fol, kw.get("description"))
        e = entries.setdefault(k, {"origin": origin, "accounts": acc, "followers": fol, "descriptions": [],
                                   "contexts": [], "month": None, "target_wording": None, "targets": [],
                                   "target_regions": []})
        for key, v in kw.items():
            if v is None:
                continue
            if key == "description":
                if v not in e["descriptions"]:
                    e["descriptions"].append(v)
            elif key == "context":
                if v not in e["contexts"]:
                    e["contexts"].append(v)
            elif not e.get(key):
                e[key] = v

    def month_of(s, pos):
        lead = None
        for lead in LEAD_RE.finditer(s, 0, pos):
            pass
        return f"{lead['y']}-{MONTHS.index(lead['m']) + 1:02d}" if lead and lead["m"] else None

    seen, partial = set(), []
    for raw in _strings(doc.get("chapters") or []):
        if "ccount" not in raw:
            continue
        s = strip_html(raw)
        if s in seen:
            continue
        seen.add(s)
        wm = WINDOW_RE.search(s)
        if wm and window is None and (TTP6_RE.search(s) or CRISIS_RE.search(s)):
            y = wm.group("y") or wm.group("yb")
            m1 = wm.group("m1") or wm.group("m1b")
            m2 = wm.group("m2") or wm.group("m2b")
            window = (f"{y}-{'01' if m1 == 'January' else '07'}-01", f"{y}-{'06-30' if m2 == 'June' else '12-31'}")
        read = []                                   # where the descriptions already read with their figures stand
        for m in TTP6_RE.finditer(s):
            read.append(m.span())
            desc = m.group("desc").strip()
            origin = _origin(desc) or _origin(m.group("label"))
            tg, rg, tw = _target(desc)
            put(origin, _int(m.group("acc")), _int(m.group("fol")), description=desc, targets=tg, target_regions=rg,
                target_wording=tw, context="Commitment 14 (TTP 6): networks targeting European audiences")
        for m in CRISIS_RE.finditer(s):
            read.append(m.span())
            desc = re.sub(r"\s+", " ", m.group("desc")).strip()
            origin = _origin(desc) or _origin(m.group("origin"))
            heads = [h.group(1) for h in CRISIS_HEAD_RE.finditer(s[: m.start()])]
            tg, rg, tw = _target(desc)
            put(origin, _int(m.group("acc")), _int(m.group("fol")), description=desc, targets=tg, target_regions=rg,
                target_wording=tw, context=("Crisis chapter: " + heads[-1]) if heads else "Crisis chapter")
        for m in ELECTION_RE.finditer(s):
            cc = text.country_code(m.group("origin").strip())
            tg, rg, tw = _target("targeting " + m.group("target"))
            put([cc] if cc else [], _int(m.group("acc")), _int(m.group("fol")), month=month_of(s, m.start()),
                targets=tg, target_regions=rg, target_wording=tw, context="Elections chapter")
        for m in list(FIGURES_BELOW_RE.finditer(s)) + list(FIGURES_IN_FRONT_RE.finditer(s)):
            read.append(m.span())
            desc = re.sub(r"\s+", " ", m.group("desc")).strip()
            tg, rg, tw = _target(desc)
            kw = {"month": month_of(s, m.start()), "description": desc, "targets": tg, "target_regions": rg,
                  "target_wording": tw, "context": "Elections chapter"}
            if m.group("fol"):
                put(_origin(desc), _int(m.group("acc")), _int(m.group("fol")), **kw)
            else:
                partial.append((_origin(desc), _int(m.group("acc")), kw))
        for m in DESCRIBED_RE.finditer(s):
            if not any(a <= m.start() < b for a, b in read):
                desc = re.sub(r"\s+", " ", m.group("desc")).strip()
                tg, rg, tw = _target(desc)
                partial.append((_origin(desc), None, {
                    "month": month_of(s, m.start()), "description": desc, "targets": tg, "target_regions": rg,
                    "target_wording": tw, "context": "Elections chapter"}))
    # A network described without its figures is the one another chapter gives with them when the description is the
    # same, or the origin and the number of accounts are.
    for origin, acc, kw in partial:
        whole = next((e for e in entries.values() if e["followers"] is not None and (
            kw["description"] in e["descriptions"]
            or (acc is not None and (e["origin"], e["accounts"]) == (origin, acc)))), None)
        if whole:
            kw.pop("description")
            put(whole["origin"], whole["accounts"], whole["followers"], **kw)
        else:
            put(origin, acc, None, **kw)
    return {"id": doc.get("id"), "name": doc.get("name"), "published": doc.get("publish_date"),
            "window": window, "entries": list(entries.values())}


def _key(n, e: dict, taken: set) -> str:
    """The item's key: origin, accounts and followers, "-" for a figure TikTok does not give, and the targets where it
    gives no figure at all. A number follows when an earlier network of the report has the same key."""
    figures = [str(x) if x is not None else "-" for x in (e["accounts"], e["followers"])]
    key = f"tiktok:r{n}:{(e['origin'][0] if e['origin'] else 'XX').lower()}:" + ":".join(figures)
    if e["accounts"] is None:
        key += ":" + "+".join(e["targets"]).lower()
    first, i = key, 2
    while key in taken:
        key, i = f"{first}:{i}", i + 1
    taken.add(key)
    return key


def build_records(reports: list[dict]) -> list[dict]:
    out, taken = [], set()
    for rep in reports:
        n = rep["id"]
        pub = (rep.get("published") or "")[:19] + "Z" if rep.get("published") else None
        for e in rep["entries"]:
            origin = e["origin"]
            key = _key(n, e, taken)
            descs, withheld = [], 0
            for d in e["descriptions"]:
                t, w = text.scrub(d)
                descs.append(t)
                withheld += w
            sentences = []
            for d in descs:
                sentences += re.split(r"(?<=[.!?])\s+", d)
            where = text.scrub(e["target_wording"])[0] if e["target_wording"] else None
            origin_name = None
            if origin:
                from tic_doctrine import geo
                origin_name = geo.name(origin[0])
            # TikTok's report 9 text ends "targeted a Ukrainian." with no noun; the title says "audience" like the others.
            where_title = re.sub(r"^targeting\b", "targeted", where or "")
            where_title = re.sub(r"^(targeted an? [\w-]+)$", r"\1 audience", where_title)
            title = ("TikTok removed a network" + (f" of {e['accounts']:,} accounts" if e["accounts"] is not None else "")
                     + (f" operated from {origin_name}" if origin_name else "")
                     + (f" that {where_title}" if where_title else ""))
            tg, named, audience = list(e["targets"]), [], None
            split = _diaspora_split(where, tg) if where else None
            if split:
                tg, named, audience = split
            wording = None
            for d in descs:
                m = (re.search(r"(?:We )?assess(?:ed)? that this network operated from [^.]+?(?= and target|\.)", d)
                     or re.search(r"operat(?:ed|ing) from [A-Z][^.,]*?(?= and target| that |[.,])", d))
                if m:
                    wording = m.group(0)
                    break
            out.append({
                "key": key, "lane": "tiktok", "publisher": "tiktok",
                "disclosure": {"id": f"tiktok:report-{n}",
                               "title": f"TikTok, Code of Conduct on Disinformation report: {rep.get('name')}",
                               "url": REPORT_PAGE.format(n=n)},
                "title": title,
                "operation_name": None,
                "named_operations": text.named_operations(" ".join(descs)),
                "period": e["month"] or (f"{rep['window'][0][:7]} to {rep['window'][1][:7]}" if rep.get("window") else None),
                "removed_window": rep.get("window"),
                "removed_month": e["month"],
                "disclosed_at": pub,
                # Report 8's publish_date is midnight with zeros (a date); report 9's carries a time.
                "disclosed_precision": "day" if pub and pub.endswith("T00:00:00Z") else None,
                "origin": origin, "origin_text": origin_name,
                "origin_wording": wording or (f"Network Origin: {origin_name}" if origin_name else None),
                "origin_level": "moderate" if origin else "none",
                "alignment": [],
                "targets": tg, "target_regions": e["target_regions"], "target_text": where,
                "countries_named": named,
                **({"audience": audience} if audience else {}),
                "platforms": ["TikTok"],
                "counts": {k: e[k] for k in ("accounts", "followers") if e[k] is not None},
                "contexts": e["contexts"],
                "summary": " ".join(descs) or None,
                "summary_note": ("TikTok's description from its Code of Conduct report, via the EU Transparency Centre; "
                                 "names withheld by Undertow.") if descs else None,
                "orgs": [],
                "url": REPORT_PAGE.format(n=n),
                "withheld": withheld,
                "disarm": disarm.map_text(sentences),
            })
    return out


def is_report(body: bytes) -> dict | None:
    try:
        doc = json.loads(body)
    except ValueError:
        return None
    return doc if isinstance(doc, dict) and doc.get("chapters") else None
