"""Sanctions lanes: government designations of organisations for election interference or information manipulation.

One item per designated organisation, read from the official list itself each run:
- `ofac`: the US Treasury's SDN list (OFAC). Kept: every organisation designated under a programme in
  config/sanctions.json (E.O. 13848, foreign interference in US elections), and any organisation on any programme
  whose printed name or alias is one config/sanctions.json gives for an organisation a publisher names as running a
  tracked operation.
- `eusanctions`: the EU's consolidated financial sanctions list (Financial Sanctions Files). Kept the same way, with
  the EU's regime on Russia's destabilising activities (its "hybrid" regime), which covers information manipulation.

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
# request without a User-Agent, which fetch.get always sends). Public domain, CC0 in OFAC's own data.json.
OFAC_EXPORTS = "https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports"
OFAC_SDN_CSV = f"{OFAC_EXPORTS}/SDN.CSV"
OFAC_ALT_CSV = f"{OFAC_EXPORTS}/ALT.CSV"
OFAC_ADD_CSV = f"{OFAC_EXPORTS}/ADD.CSV"
# The SDN list in OFAC's advanced XML (zipped): read only for each entry's date, which the CSV files do not carry.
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


def parse_sdn_advanced_dates(body: bytes) -> dict[str, str]:
    """{entry id: "YYYY-MM-DD"} from sdn_advanced.zip: the "Created" date (EntryEvent type 1) of each
    SanctionsEntry, whose ProfileID is the entry id in sdn.csv; the earliest counts. Raises when the file holds none,
    so a changed layout is not read as a list without dates."""
    dates: dict[str, str] = {}
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        member = next(n for n in z.namelist() if n.lower().endswith(".xml"))
        with z.open(member) as fh:
            for _, el in ET.iterparse(fh):
                tag = el.tag.rsplit("}", 1)[-1]
                if tag == "SanctionsEntry":
                    for event in el.findall("{*}EntryEvent"):
                        if event.get("EntryEventTypeID") != "1":
                            continue
                        try:
                            day = datetime(*(int(event.findtext("{*}Date/{*}" + k) or "")
                                             for k in ("Year", "Month", "Day"))).strftime("%Y-%m-%d")
                        except ValueError:
                            continue
                        uid = el.get("ProfileID") or ""
                        dates[uid] = min(day, dates.get(uid, day))
                if tag in ("SanctionsEntry", "DistinctParty", "IDRegDocument", "Location", "ProfileRelationship"):
                    el.clear()
    if not dates:
        raise ValueError("no entry dates in the advanced XML")
    return dates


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


def ofac_entries(sdn: dict, alt: dict, add: dict, dates: dict) -> list[dict]:
    """The SDN list as plain entries for select()."""
    out = []
    for uid, e in sdn.items():
        out.append({"id": uid, "type": "entity" if e["type"] == "entity" else "individual" if e["type"] == "individual"
                    else e["type"], "name": e["name"], "aliases": alt.get(uid, []), "programmes": e["programmes"],
                    "countries": sorted({ISO_COUNTRY.get(c, c) for c in add.get(uid, [])}), "designated": dates.get(uid),
                    "notice": None})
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
    entry's designation date, and for each programme the earliest act that lists it (its Official Journal address on
    eur-lex, its title and publication date). Remarks, birth dates and identity documents are never read."""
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
        acts: dict[str, dict] = {}
        for r in e.findall("e:regulation", EU_NS):
            prog, day = r.get("programme"), _iso_day(r.get("publicationDate"))
            if not prog:
                continue
            url = (r.findtext("e:publicationUrl", default="", namespaces=EU_NS) or "").strip()
            act = {"day": day, "url": url if url.startswith("https://eur-lex.europa.eu/") else None,
                   "title": (r.get("numberTitle") or "").strip() or None}
            old = acts.get(prog)
            if old is None or (day and (not old["day"] or day < old["day"])):
                acts[prog] = act
        cs = [x.get("countryIso2Code") for tag in ("e:citizenship", "e:address") for x in e.findall(tag, EU_NS)]
        out.append({"id": lid, "type": {"person": "individual", "enterprise": "entity"}.get(code, code or "unknown"),
                    "name": " ".join(pick.get("wholeName").split()) if pick is not None else None,
                    "aliases": [a.get("wholeName").strip() for a in aliases], "programmes": sorted(acts),
                    "countries": sorted({c for c in cs if c and c != "00"}),
                    "designated": _iso_day(e.get("designationDate")), "acts": acts})
    return root.get("generationDate"), out


def eu_notice(e: dict, prog: str | None) -> tuple[str, str]:
    """The Official Journal act that listed the entry under the programme, or the list's own page."""
    act = (e.get("acts") or {}).get(prog) or {}
    if act.get("url"):
        title = act.get("title") or "EU legal act"
        return act["url"], f"{title} ({_dmy(act['day'])})" if act.get("day") else title
    return EU_PAGE, "EU consolidated list of persons, groups and entities subject to financial sanctions"


# --- Selection and records ----------------------------------------------------------------------------------------

def _dmy(day: str) -> str:
    d = datetime.strptime(day, "%Y-%m-%d")
    return f"{d.day} {d:%b %Y}"


def day_of(e: dict, prog: str | None) -> str | None:
    """The day an entry was designated under a programme: the EU's earliest act for it, else the entry's own date."""
    act = (e.get("acts") or {}).get(prog) or {}
    return act.get("day") or e.get("designated")


def select(lane: str, entries: list[dict]) -> tuple[list[dict], dict]:
    """The organisations a lane keeps, and the counts the page shows: individuals designated per (day, programme)
    under a kept programme (never their names), and entries withheld because their name reads as a person's."""
    progs = config()[lane]["programmes"]
    kept, withheld = [], 0
    people: Counter = Counter()
    for e in entries:
        inf = [p for p in e["programmes"] if p in progs]
        if e["type"] == "individual":
            for p in inf:
                people[(day_of(e, p), p)] += 1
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
    return kept, {"individuals": {f"{d or 'undated'}|{p}": n for (d, p), n in sorted(people.items(), key=lambda x: (str(x[0][0]), x[0][1]))},
                  "withheld_personal_business": withheld}


def notice(lane: str, e: dict, day: str | None, prog: str | None) -> tuple[str, str]:
    """The publisher's own notice for an entry's designation: its address and title."""
    if lane == "eusanctions":
        return eu_notice(e, prog)
    return ofac_notice(day)


def build_records(lane: str, kept: list[dict], counts: dict) -> list[dict]:
    cfg = config()[lane]
    progs = cfg["programmes"]
    out = []
    want = {o: set((r.get("programmes") or {}).get(lane) or []) for o, r in (config().get("organisations") or {}).items()}
    for e in kept:
        inf = e["influence_programmes"]
        matched = [p for p in e["programmes"] if p in want.get(e.get("org"), set())]
        prog = inf[0] if inf else matched[0] if matched else e["programmes"][0] if e["programmes"] else None
        day = day_of(e, prog)
        url, ntitle = notice(lane, e, day, prog)
        label = progs.get(prog, prog) if prog else "a sanctions programme"
        people = sum(n for k, n in counts["individuals"].items() if k.split("|")[0] == (day or "undated") and k.split("|")[1] in inf)
        org = e.get("org")
        name = org or e["name"]
        out.append({
            "key": f"{lane}:{e['id']}", "lane": lane, "publisher": lane,
            "disclosure": {"id": f"{lane}:{day or 'undated'}:{prog}", "title": ntitle, "url": url},
            "title": f"{cfg['short']}: {name} designated under {prog}",
            "operation_name": None, "named_operations": [],
            "operations_via_org": operations_for(org) if org else [],
            "period": None,
            "disclosed_at": f"{day}T00:00:00Z" if day else None, "disclosed_precision": "day" if day else None,
            "origin": [], "origin_text": None, "origin_wording": None, "origin_level": None,
            "alignment": [], "targets": [], "target_regions": [], "countries_named": [],
            "platforms": [], "counts": {}, "behaviours": [], "summary": None, "summary_note": None,
            "orgs": [{"name": org, "country": org_country(org)}] if org else [],
            "designation": {"list": LIST_ID[lane], "entry_id": e["id"], "printed_name": e["name"],
                            "programmes": e["programmes"], "influence_programmes": inf,
                            "programme_label": label, "designated": day,
                            "basis": "programme" if inf else "organisation",
                            "individuals_same_day": people if inf else None,
                            "countries": e.get("countries") or []},
            "url": url, "withheld": 0, "disarm": [],
        })
    return out


def summary(r: dict) -> str:
    from . import listings, text
    d = r["designation"]
    cfg = config()[r["publisher"]]
    who = r["orgs"][0]["name"] if r.get("orgs") else d["printed_name"]
    when = f"on {_dmy(d['designated'])}" if d.get("designated") else "(the list gives no date)"
    under = d["programme_label"] if d["basis"] == "programme" else ", ".join(d["programmes"])
    bits = [f"{cfg['publisher']} designated {who} {when} under {under}."]
    if r.get("orgs") and d["printed_name"] and norm(d["printed_name"]) != norm(who):
        bits.append(f"The list prints the name as {d['printed_name']}.")
    if r.get("operations_via_org"):
        names = {o["id"]: o["name"] for o in text.operations()}
        ops = ", ".join(names.get(o, o) for o in r["operations_via_org"])
        bits.append(f"{'It is kept because p' if d['basis'] == 'organisation' else 'P'}ublishers name {who} as running "
                    f"{ops}; the designation itself does not name {'it' if len(r['operations_via_org']) == 1 else 'them'}.")
    n = d.get("individuals_same_day")
    if n:
        bits.append(f"{n} individual{'s were' if n != 1 else ' was'} designated the same day under the same programme; "
                    "Undertow keeps no person's name.")
    listed = listings.sentence(r.get("orgs"))
    bits.append(listed or "A designation is the government's legal act against the organisation: it is not an "
                          "origin and changes no confidence.")
    bits.append("An origin is never a finding of who directed it.")
    return " ".join(bits)
