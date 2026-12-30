"""Sanctions lanes: government designations of organisations for election interference or information manipulation.

One item per designated organisation, read from the official list itself each run:
- `ofac`: the US Treasury's SDN list (OFAC). Kept: every organisation designated under a programme in
  config/sanctions.json (E.O. 13848, foreign interference in US elections), and any organisation on any programme
  whose printed name or alias is one config/sanctions.json gives for an organisation a publisher names as running a
  tracked operation.
- `eusanctions`: the EU's consolidated financial sanctions list (Financial Sanctions Files). Kept the same way, with
  the EU's regime on Russia's destabilising activities (its "hybrid" regime), which covers information manipulation.

A list says when an entry was first listed and which programmes it is under now. It does not date each programme, and
a programme can be added years later: E.O. 13848 of 2018 is on entries first listed in 2007. So an item says
"designated under" a programme, with the day, only where that day can belong to that programme and to nothing else on
the entry (designated_on). Every other item says when the organisation was first listed and what it is listed under now.

Organisations only. A person on the list is never kept: the item says how many individuals were designated the same
day under the same programme, and nothing else about them. Birth dates, addresses, identity documents, remarks and
reasons are never kept either. An entry whose printed name looks like a person's business (an individual
entrepreneur, "IP ...") is counted as withheld and not kept.

A designation is the government's legal act against the organisation. It is not a disclosure of an operation, it is
never read as an origin, and it changes no confidence: the item names no operation of its own, and an organisation
matched to one keeps the link apart (`operations_via_org`), so it never counts as a publisher naming the operation.

The list parsers are copied from Headwind's (headwind/sanctions.py), which reads the same files.
"""
from __future__ import annotations

import csv
import io
import json
import re
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from datetime import datetime
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config" / "sanctions.json"

# OFAC's Sanctions List Service (the files moved here from www.treasury.gov/ofac/downloads/ in May 2024; it refuses a
# request without a User-Agent, which fetch.get always sends). Public domain as a US government work.
OFAC_EXPORTS = "https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports"
OFAC_SDN_CSV = f"{OFAC_EXPORTS}/SDN.CSV"
OFAC_ALT_CSV = f"{OFAC_EXPORTS}/ALT.CSV"
OFAC_ADD_CSV = f"{OFAC_EXPORTS}/ADD.CSV"
# The SDN list in OFAC's advanced XML (zipped): read only for the day each entry was first listed and its legal bases,
# which the CSV files do not carry.
OFAC_ADVANCED_ZIP = f"{OFAC_EXPORTS}/SDN_ADVANCED.ZIP"
OFAC_RECENT = "https://ofac.treasury.gov/recent-actions"

# The EU's Financial Sanctions Files, XML v1.1. The token is the public one the Commission's own RSS feed and the EU
# open data portal give for these files (the same for everyone; no account). About 26 MB.
EU_XML = "https://webgate.ec.europa.eu/fsd/fsf/public/files/xmlFullSanctionsList_1_1/content?token=dG9rZW4tMjAxNw"
EU_PAGE = ("https://data.europa.eu/data/datasets/"
           "consolidated-list-of-persons-groups-and-entities-subject-to-eu-financial-sanctions")
EU_NS = {"e": "http://eu.europa.ec/fpi/fsd/export"}

LANES = ("ofac", "eusanctions")
LIST_ID = {"ofac": "ofac-sdn", "eusanctions": "eu-fsf"}

# Words that say a printed organisation name is a person's own business: never kept.
PERSONAL_BUSINESS = re.compile(r"^(?:IP|I\.P\.|INDIVIDUAL ENTREPRENEUR|ИП|SOLE PROPRIETOR)\b", re.I)
# Legal forms dropped before names are compared.
LEGAL_FORMS = {"LLC", "OOO", "ANO", "AO", "JSC", "OJSC", "PJSC", "CJSC", "ZAO", "PAO", "LTD", "LIMITED", "LIABILITY",
               "COMPANY", "AUTONOMOUS", "NON", "PROFIT", "NONPROFIT", "ORGANIZATION", "ORGANISATION", "THE", "OF",
               "INC", "CO", "CORP", "CORPORATION", "GROUP", "OBSHCHESTVO", "S", "OGRANICHENNOI", "OTVETSTVENNOSTYU",
               "AVTONOMNAYA", "NEKOMMERCHESKAYA", "ORGANIZATSIYA"}


@lru_cache(maxsize=1)
def config() -> dict:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def norm(name: str | None) -> str:
    """A name reduced for comparison: letters and digits only, upper case, accents and legal forms dropped."""
    s = unicodedata.normalize("NFKD", name or "")
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).upper()
    words = [w for w in re.split(r"[^0-9A-ZА-ЯЁ]+", s) if w and w not in LEGAL_FORMS]
    return " ".join(words)


@lru_cache(maxsize=1)
def _org_names() -> dict[str, str]:
    """{normalised name: organisation} from config/sanctions.json's identity table."""
    out = {}
    for org, row in (config().get("organisations") or {}).items():
        for n in [org] + list(row.get("names") or []):
            out[norm(n)] = org
    return out


def match_org(lane: str, names, countries=(), programmes=()) -> str | None:
    """The hand-kept organisation an entry is: one of its printed names is one the identity table gives for it (after
    normalising), its address countries include the table's country (or it has none), and it carries one of the
    programmes the table gives for this list."""
    table = config().get("organisations") or {}
    forms = []
    for n in names:
        # Lists often print a name with another form in brackets: try the whole, the part outside, each part inside.
        forms += [n, re.sub(r"\([^)]*\)", " ", n or "")] + re.findall(r"\(([^)]*)\)", n or "")
    for n in forms:
        org = _org_names().get(norm(n))
        if not org:
            continue
        cc = table[org].get("country")
        if cc and countries and cc not in countries:
            continue
        want = (table[org].get("programmes") or {}).get(lane)
        if not want or not set(want) & set(programmes):
            continue
        return org
    return None


def operations_for(org: str) -> list[str]:
    """The tracked operations whose entry in config/operations.json names this organisation as running it."""
    ops = json.loads((ROOT / "config" / "operations.json").read_text(encoding="utf-8"))["operations"]
    return [o["id"] for o in ops if any(g["name"] == org for g in o.get("orgs") or [])]


def org_country(org: str) -> str | None:
    return (config().get("organisations") or {}).get(org, {}).get("country")


# --- OFAC ---------------------------------------------------------------------------------------------------------

def _blank(s: str | None) -> str | None:
    s = (s or "").strip()
    return None if s in ("", "-0-") else s


def parse_sdn_csv(text: str) -> dict[str, dict]:
    """sdn.csv has no header: uid, name, type, programs, ... A blank type ("-0-") is an entity."""
    out = {}
    for row in csv.reader(io.StringIO(text)):
        if len(row) < 4 or not row[0].strip().isdigit():
            continue
        kind = (row[2] or "").strip()
        progs = [p.strip() for p in re.split(r"\]\s*\[", row[3].strip().strip("[]")) if p.strip() and p.strip() != "-0-"]
        out[row[0].strip()] = {"type": "entity" if kind in ("", "-0-") else kind.lower(), "name": _blank(row[1]),
                               "programmes": sorted(progs)}
    return out


def parse_alt_csv(text: str) -> dict[str, list[str]]:
    """alt.csv (no header: uid, alt number, alt type, alt name, remarks): each entry's other names."""
    out: dict[str, list[str]] = {}
    for row in csv.reader(io.StringIO(text)):
        if len(row) > 3 and row[0].strip().isdigit() and _blank(row[3]):
            out.setdefault(row[0].strip(), []).append(row[3].strip())
    return out


def parse_add_csv(text: str) -> dict[str, list[str]]:
    """add.csv's address countries per entry (only the country)."""
    out: dict[str, set] = {}
    for row in csv.reader(io.StringIO(text)):
        if len(row) > 4 and row[0].strip().isdigit() and _blank(row[4]):
            out.setdefault(row[0].strip(), set()).add(row[4].strip())
    return {k: sorted(v) for k, v in out.items()}


def parse_sdn_advanced(body: bytes) -> dict[str, dict]:
    """{entry id: {"listed": "YYYY-MM-DD", "legal_bases": [names]}} from sdn_advanced.zip. The ProfileID of each
    SanctionsEntry is the entry id in sdn.csv. Its "Created" events (EntryEvent type 1) each name one legal basis, by
    its id in the file's own table, and a day; the earliest day counts. The day is the entry's and not the legal
    basis's: every event of an entry carries the same one, also where a basis is younger than the entry. Raises when
    the file holds no day, so a changed layout is not read as a list without dates."""
    names: dict[str, str] = {}
    out: dict[str, dict] = {}
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        member = next(n for n in z.namelist() if n.lower().endswith(".xml"))
        with z.open(member) as fh:
            for _, el in ET.iterparse(fh):
                tag = el.tag.rsplit("}", 1)[-1]
                if tag == "LegalBasis" and el.get("ID"):
                    names[el.get("ID")] = " ".join((el.text or "").split())
                elif tag == "SanctionsEntry":
                    uid = el.get("ProfileID") or ""
                    for event in el.findall("{*}EntryEvent"):
                        if event.get("EntryEventTypeID") != "1":
                            continue
                        try:
                            day = datetime(*(int(event.findtext("{*}Date/{*}" + k) or "")
                                             for k in ("Year", "Month", "Day"))).strftime("%Y-%m-%d")
                        except ValueError:
                            continue
                        e = out.setdefault(uid, {"listed": day, "legal_bases": []})
                        e["listed"] = min(day, e["listed"])
                        basis = event.get("LegalBasisID")
                        if basis:
                            basis = names.get(basis) or f"legal basis {basis}"
                            if basis not in e["legal_bases"]:
                                e["legal_bases"].append(basis)
                if tag in ("SanctionsEntry", "DistinctParty", "IDRegDocument", "Location", "ProfileRelationship"):
                    el.clear()
    if not out:
        raise ValueError("no entry dates in the advanced XML")
    return out


# OFAC's address country names (ADD.CSV) as ISO 3166-1 alpha-2 codes. A name not in the table stays as printed in
# the designation's countries and is never used as an actor's country (feed.actors keeps only two-letter codes).
ISO_COUNTRY = {
    "Afghanistan": "AF", "Algeria": "DZ", "Argentina": "AR", "Armenia": "AM", "Austria": "AT", "Azerbaijan": "AZ",
    "Bahrain": "BH", "Bangladesh": "BD", "Belarus": "BY", "Belgium": "BE", "Bosnia and Herzegovina": "BA",
    "Brazil": "BR", "British Virgin Islands": "VG", "Bulgaria": "BG", "Burma": "MM", "Cambodia": "KH", "Canada": "CA",
    "Central African Republic": "CF", "China": "CN", "Colombia": "CO", "Cuba": "CU", "Cyprus": "CY",
    "Czech Republic": "CZ", "Czechia": "CZ", "Congo, Democratic Republic of the": "CD", "Denmark": "DK",
    "Egypt": "EG", "Eritrea": "ER", "Estonia": "EE", "Ethiopia": "ET", "Finland": "FI", "France": "FR",
    "Georgia": "GE", "Germany": "DE", "Greece": "GR", "Hong Kong": "HK", "Hungary": "HU", "India": "IN",
    "Indonesia": "ID", "Iran": "IR", "Iraq": "IQ", "Ireland": "IE", "Israel": "IL", "Italy": "IT", "Japan": "JP",
    "Jordan": "JO", "Kazakhstan": "KZ", "Kenya": "KE", "Korea, North": "KP", "Korea, South": "KR", "Kuwait": "KW",
    "Kyrgyzstan": "KG", "Latvia": "LV", "Lebanon": "LB", "Libya": "LY", "Liechtenstein": "LI", "Lithuania": "LT",
    "Luxembourg": "LU", "Malaysia": "MY", "Mali": "ML", "Malta": "MT", "Marshall Islands": "MH", "Mexico": "MX",
    "Moldova": "MD", "Mongolia": "MN", "Montenegro": "ME", "Netherlands": "NL", "Nicaragua": "NI", "Nigeria": "NG",
    "North Macedonia, The Republic of": "MK", "Norway": "NO", "Oman": "OM", "Pakistan": "PK", "Panama": "PA",
    "Philippines": "PH", "Poland": "PL", "Portugal": "PT", "Qatar": "QA", "Romania": "RO", "Russia": "RU",
    "Saudi Arabia": "SA", "Serbia": "RS", "Seychelles": "SC", "Singapore": "SG", "Slovakia": "SK", "Slovenia": "SI",
    "Somalia": "SO", "South Africa": "ZA", "South Sudan": "SS", "Spain": "ES", "Sri Lanka": "LK", "Sudan": "SD",
    "Sweden": "SE", "Switzerland": "CH", "Syria": "SY", "Taiwan": "TW", "Tajikistan": "TJ", "Thailand": "TH",
    "Turkey": "TR", "Turkmenistan": "TM", "Uganda": "UG", "Ukraine": "UA", "United Arab Emirates": "AE",
    "United Kingdom": "GB", "United States": "US", "Uzbekistan": "UZ", "Venezuela": "VE", "Vietnam": "VN",
    "Yemen": "YE", "Zimbabwe": "ZW",
}


def ofac_entries(sdn: dict, alt: dict, add: dict, advanced: dict) -> list[dict]:
    """The SDN list as plain entries for select()."""
    out = []
    for uid, e in sdn.items():
        adv = advanced.get(uid) or {}
        out.append({"id": uid, "type": "entity" if e["type"] == "entity" else "individual" if e["type"] == "individual"
                    else e["type"], "name": e["name"], "aliases": alt.get(uid, []), "programmes": e["programmes"],
                    "countries": sorted({ISO_COUNTRY.get(c, c) for c in add.get(uid, [])}), "listed": adv.get("listed"),
                    "legal_bases": list(adv.get("legal_bases") or [])})
    return out


def ofac_notice(day: str | None) -> tuple[str, str]:
    """OFAC's Recent Actions page for a day, and its title."""
    if not day:
        return OFAC_RECENT, "OFAC Recent Actions"
    return f"{OFAC_RECENT}/{day.replace('-', '')}", f"OFAC Recent Actions, {_dmy(day)}"


# --- EU -----------------------------------------------------------------------------------------------------------

def _iso_day(text: str | None) -> str | None:
    t = (text or "").strip()[:10]
    return t if re.fullmatch(r"\d{4}-\d{2}-\d{2}", t) else None


def _alias_order(a) -> tuple:
    """English first, then a name in Latin letters, then the lowest alias id. The list gives each name in many EU
    languages, and its lowest id is often a Romanian or Russian one."""
    lid = (a.get("logicalId") or "").strip()
    lang = (a.get("nameLanguage") or "").strip().upper()
    latin = not re.search(r"[Ͱ-ϿЀ-ԯ]", a.get("wholeName") or "")
    return (lang not in ("EN", ""), not latin, 0 if lid.isdigit() else 1, int(lid) if lid.isdigit() else 0)


def parse_eu_xml(body: bytes) -> tuple[str | None, list[dict]]:
    """The EU Financial Sanctions Files, XML v1.1: one sanctionEntity per entry, keyed on its logicalId. Kept per
    entry: type, its printed names (nameAlias wholeName; the name shown is the strong English alias in Latin letters
    with the lowest alias id, so it does not move between files), programmes, address and citizenship countries, the
    day the entry was first listed, and by publication day the Official Journal acts the entry names (address on
    eur-lex and title). Remarks, birth dates and identity documents are never read.

    The act in an entry's own `regulation` is the last one that amended it, so its date is not the listing's. The day
    is the entry's designationDate, and the act that listed it is found by that day, also among the
    `regulationSummary` of the entry's names and addresses. An entry without a designationDate (582 of 8,009 on 16 Dec
    2026) takes the day of the earliest act it names, which is the listing day on every other entry of the hybrid
    regime."""
    root = ET.fromstring(body)
    out = []
    for e in root.findall("e:sanctionEntity", EU_NS):
        lid = (e.get("logicalId") or "").strip()
        if not lid:
            continue
        st = e.find("e:subjectType", EU_NS)
        code = st.get("code") if st is not None else None
        aliases = [a for a in e.findall("e:nameAlias", EU_NS) if (a.get("wholeName") or "").strip()]
        strong = [a for a in aliases if a.get("strong") == "true"]
        pick = min(strong or aliases, key=_alias_order) if aliases else None
        regs = e.findall("e:regulation", EU_NS)
        acts: dict[str, dict] = {}
        for r in regs + e.findall(".//e:regulationSummary", EU_NS):
            day = _iso_day(r.get("publicationDate"))
            url = (r.findtext("e:publicationUrl", default="", namespaces=EU_NS) or r.get("publicationUrl") or "").strip()
            act = {"url": url if url.startswith("https://eur-lex.europa.eu/") else None,
                   "title": (r.get("numberTitle") or "").strip() or None}
            if day and not (acts.get(day) or {}).get("url"):
                acts[day] = act
        cs = [x.get("countryIso2Code") for tag in ("e:citizenship", "e:address") for x in e.findall(tag, EU_NS)]
        out.append({"id": lid, "type": {"person": "individual", "enterprise": "entity"}.get(code, code or "unknown"),
                    "name": " ".join(pick.get("wholeName").split()) if pick is not None else None,
                    "aliases": [a.get("wholeName").strip() for a in aliases],
                    "programmes": sorted({r.get("programme") for r in regs if r.get("programme")}),
                    "countries": sorted({c for c in cs if c and c != "00"}),
                    "listed": _iso_day(e.get("designationDate")) or min(acts, default=None), "acts": acts})
    return root.get("generationDate"), out


def eu_notice(e: dict) -> tuple[str, str]:
    """The Official Journal act of the day the entry was first listed, or the list's own page when the entry names no
    act of that day."""
    act = (e.get("acts") or {}).get(e.get("listed")) or {}
    if act.get("url"):
        return act["url"], f"{act.get('title') or 'EU legal act'} ({_dmy(e['listed'])})"
    return EU_PAGE, "EU consolidated list of persons, groups and entities subject to financial sanctions"


# --- Selection and records ----------------------------------------------------------------------------------------

def _dmy(day: str) -> str:
    d = datetime.strptime(day, "%Y-%m-%d")
    return f"{d.day} {d:%b %Y}"


def order(label: str | None) -> str | None:
    """The number of the executive order in a programme's tag ("ELECTION-EO13848") or in a legal basis ("Executive
    Order 13848 (Election)"), else None."""
    m = re.search(r"\b(?:E\.?O\.?|Executive Order)\s?(\d{5})\b", label or "")
    return m[1] if m else None


def designated_on(lane: str, e: dict, prog: str | None) -> str | None:
    """The day an entry was designated under a programme, or None when the list does not show it.

    The list gives one day, the day the entry was first listed. It is the programme's day only when both hold:
    - it is not before the act behind the programme (config/sanctions.json, `starts`)
    - nothing else on the entry can explain it. The other explanations are the entry's other legal bases where the
      list gives them (OFAC's advanced file), otherwise its other programmes. One that began after the day explains
      nothing; one whose start is not in the configuration is taken to be able to explain it."""
    day = e.get("listed")
    starts = {p: s["day"] for p, s in (config()[lane].get("starts") or {}).items()}
    if not day or not prog or day < starts.get(prog, day):
        return None
    bases = e.get("legal_bases") or []
    if bases and order(prog):
        if order(prog) not in {order(b) for b in bases}:
            return None
        began = {order(p): d for p, d in starts.items() if order(p)}
        others = [began.get(order(b)) for b in bases if order(b) != order(prog)]
    else:
        others = [starts.get(p) for p in e["programmes"] if p != prog]
    return None if any(d is None or d <= day for d in others) else day


def _tally(c: Counter) -> dict:
    return {f"{d or 'undated'}|{p}": n for (d, p), n in sorted(c.items(), key=lambda x: (str(x[0][0]), x[0][1]))}


def _on(tally: dict | None, day: str, progs) -> int:
    return sum(n for k, n in (tally or {}).items() if k.split("|")[0] == day and k.split("|")[1] in progs)


def select(lane: str, entries: list[dict]) -> tuple[list[dict], dict]:
    """The organisations a lane keeps, and the counts the page shows, never with a name: individuals under a kept
    programme by the day they were designated under it ("undated" where the list does not show that day), the same
    individuals by the day they were first listed, and entries withheld because their name reads as a person's."""
    progs = config()[lane]["programmes"]
    kept, withheld = [], 0
    people: Counter = Counter()
    first: Counter = Counter()
    for e in entries:
        inf = [p for p in e["programmes"] if p in progs]
        if e["type"] == "individual":
            for p in inf:
                people[(designated_on(lane, e, p), p)] += 1
                first[(e.get("listed"), p)] += 1
            continue
        if e["type"] != "entity":
            continue
        org = match_org(lane, [e["name"]] + list(e.get("aliases") or []), e.get("countries") or (), e["programmes"])
        if not inf and not org:
            continue
        if not org and PERSONAL_BUSINESS.match(e["name"] or ""):
            withheld += 1
            continue
        kept.append(dict(e, influence_programmes=inf, org=org))
    return kept, {"individuals": _tally(people), "individuals_first_listed": _tally(first),
                  "withheld_personal_business": withheld}


def notice(lane: str, e: dict) -> tuple[str, str]:
    """The publisher's own notice for the day an entry was first listed: its address and title."""
    if lane == "eusanctions":
        return eu_notice(e)
    return ofac_notice(e.get("listed"))


def build_records(lane: str, kept: list[dict], counts: dict) -> list[dict]:
    cfg = config()[lane]
    progs = cfg["programmes"]
    out = []
    want = {o: set((r.get("programmes") or {}).get(lane) or []) for o, r in (config().get("organisations") or {}).items()}
    for e in kept:
        inf = e["influence_programmes"]
        matched = [p for p in e["programmes"] if p in want.get(e.get("org"), set())]
        prog = inf[0] if inf else matched[0] if matched else e["programmes"][0] if e["programmes"] else None
        listed, day = e.get("listed"), designated_on(lane, e, prog)
        url, ntitle = notice(lane, e)
        label = progs.get(prog, prog) if prog else "a sanctions programme"
        people = _on(counts["individuals"], day, inf) if day and inf else None
        org = e.get("org")
        name = org or e["name"]
        # The item's date is the day of the first listing, which is what its title and summary say it is.
        what = f"designated under {prog}" if day else f"is listed under {prog}" + (
            f" (on the list since {_dmy(listed)})" if listed else "")
        out.append({
            "key": f"{lane}:{e['id']}", "lane": lane, "publisher": lane,
            "disclosure": {"id": f"{lane}:{listed or 'undated'}:{prog}", "title": ntitle, "url": url},
            "title": f"{cfg['short']}: {name} {what}",
            "operation_name": None, "named_operations": [],
            "operations_via_org": operations_for(org) if org else [],
            "period": None,
            "disclosed_at": f"{listed}T00:00:00Z" if listed else None, "disclosed_precision": "day" if listed else None,
            "origin": [], "origin_text": None, "origin_wording": None, "origin_level": None,
            "alignment": [], "targets": [], "target_regions": [], "countries_named": [],
            "platforms": [], "counts": {}, "behaviours": [], "summary": None, "summary_note": None,
            "orgs": [{"name": org, "country": org_country(org)}] if org else [],
            "designation": {"list": LIST_ID[lane], "entry_id": e["id"], "printed_name": e["name"],
                            "programmes": e["programmes"], "influence_programmes": inf,
                            "programme_label": label, "designated": day, "first_listed": listed,
                            **({"legal_bases": e["legal_bases"]} if e.get("legal_bases") else {}),
                            "basis": "programme" if inf else "organisation",
                            "individuals_same_day": people,
                            # True when more people first listed that day carry the programme now, and the list does
                            # not show whether they have carried it since then.
                            "individuals_at_least": bool(people) and people < _on(
                                counts.get("individuals_first_listed"), day, inf),
                            "countries": e.get("countries") or []},
            "url": url, "withheld": 0, "disarm": [],
        })
    return out


def _undated(d: dict, cfg: dict, who: str, under: str) -> list[str]:
    """What an entry's listing shows when its day cannot be tied to the programme it is kept for."""
    first = d.get("first_listed")
    others = [p for p in d["programmes"] if p not in d["influence_programmes"]] if d["basis"] == "programme" else []
    more = ""
    if others:
        names = others[0] if len(others) == 1 else ", ".join(others[:-1]) + " and " + others[-1]
        more = f" and under {'another programme' if len(others) == 1 else f'{len(others)} other programmes'} ({names})"
    bits = [f"{cfg['publisher']} first listed {who} on {_dmy(first)}." if first else
            f"{cfg['publisher']} lists {who}, and the list gives no date for it.",
            f"The list now has it under {under}{more}."]
    if first:
        bits.append("It does not say when each programme was added.")
        for p in d["influence_programmes"]:
            start = (cfg.get("starts") or {}).get(p) or {}
            if start and first < start["day"]:
                bits.append(f"{start['act']} is dated {_dmy(start['day'])}, so that programme was added later.")
    return bits


def summary(r: dict) -> str:
    from . import listings, text
    d = r["designation"]
    cfg = config()[r["publisher"]]
    who = r["orgs"][0]["name"] if r.get("orgs") else d["printed_name"]
    under = d["programme_label"] if d["basis"] == "programme" else ", ".join(d["programmes"])
    if d.get("designated"):
        bits = [f"{cfg['publisher']} designated {who} on {_dmy(d['designated'])} under {under}."]
    else:
        bits = _undated(d, cfg, who, under)
    if r.get("orgs") and d["printed_name"] and norm(d["printed_name"]) != norm(who):
        bits.append(f"The list prints the name as {d['printed_name']}.")
    if r.get("operations_via_org"):
        names = {o["id"]: o["name"] for o in text.operations()}
        ops = ", ".join(names.get(o, o) for o in r["operations_via_org"])
        bits.append(f"{'It is kept because p' if d['basis'] == 'organisation' else 'P'}ublishers name {who} as running "
                    f"{ops}; the designation itself does not name {'it' if len(r['operations_via_org']) == 1 else 'them'}.")
    n = d.get("individuals_same_day")
    if n:
        least = "At least " if d.get("individuals_at_least") else ""
        bits.append(f"{least}{n} individual{'s were' if n != 1 else ' was'} designated the same day under the same "
                    "programme; Undertow keeps no person's name.")
    listed = listings.sentence(r.get("orgs"))
    bits.append(listed or "A designation is the government's legal act against the organisation: it is not an "
                          "origin and changes no confidence.")
    bits.append("An origin is never a finding of who directed it.")
    return " ".join(bits)
