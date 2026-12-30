"""Write the constructed sanctions-list fixtures (tests/fixtures/ofac_*, tests/fixtures/eu_fsf.xml) and their
MANIFEST entries.

These files are made up, in the layout of the official files, because the tests must run offline and must never hold
a real person's name. The organisation entries use names a publisher gives for organisations Undertow tracks; every
person, other organisation and date is invented. Run: python tests/make_sanctions_fixtures.py
"""
from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from undertow import sanctions  # noqa: E402

FIX = ROOT / "tests" / "fixtures"
N = "-0- "

# ent_num, SDN_Name, SDN_Type, Program, Title, Call_Sign, Vess_type, Tonnage, GRT, Vess_flag, Vess_owner, Remarks
SDN = [
    ("1001", "SOCIAL DESIGN AGENCY", N, "RUSSIA-EO14024"),
    ("1002", "AUTONOMOUS NON-PROFIT ORGANIZATION DIALOG", N, "RUSSIA-EO14024"),
    ("1003", "EXAMPLE ELECTION MEDIA CENTER", N, "IRGC] [ELECTION-EO13848"),
    ("1004", "TESTPERSON, Alpha", "individual", "ELECTION-EO13848"),
    ("1005", "TESTPERSON, Beta", "individual", "ELECTION-EO13848] [RUSSIA-EO14024"),
    ("1006", "IP EXAMPLEVICH TESTPERSON", N, "ELECTION-EO13848"),
    ("1007", "EXAMPLE SHIPPING LLC", N, "IRAN"),
    ("1008", "DIALOG LLC", N, "UKRAINE-EO13660"),
    ("1009", "TESTPERSON, Gamma", "individual", "RUSSIA-EO14024"),
    ("1010", "EXAMPLE VESSEL", "vessel", "ELECTION-EO13848"),
    ("1011", "EXAMPLE OLDER CORPS", N, "SDGT] [ELECTION-EO13848"),
    ("1012", "EXAMPLE CONTENT COMPANY LLC", N, "CYBER2] [ELECTION-EO13848"),
    ("1013", "EXAMPLE BROADCAST UNION", N, "ELECTION-EO13848] [RUSSIA-EO14024"),
]
ALT = [("1001", "11", "a.k.a.", "AGENTSTVO SOTSIALNOGO PROEKTIROVANIYA"), ("1002", "12", "a.k.a.", "ANO DIALOG"),
       ("1004", "13", "a.k.a.", "TESTALIAS, Delta")]
ADD = [("1001", "21", N, "Moscow", "Russia"), ("1002", "22", N, "Moscow", "Russia"), ("1003", "23", N, "Tehran", "Iran"),
       ("1004", "24", N, "Moscow", "Russia"), ("1008", "25", N, "Moscow", "Russia")]
DATES = {"1001": "2024-03-20", "1002": "2024-09-04", "1003": "2024-12-31", "1004": "2024-12-31", "1005": "2024-12-31",
         "1006": "2024-12-31", "1007": "2019-05-01", "1008": "2022-02-24", "1009": "2024-03-20", "1010": "2024-12-31",
         "1011": "2007-10-25", "1012": "2021-04-15", "1013": "2020-10-22"}
# The file's own table of legal bases, and the ones each entry names. As in the official file, an entry has one
# "Created" event for each legal basis, and every event carries the day the entry was first listed.
BASES = {"1": "Unknown", "1828": "Executive Order 13224 (Terrorism)", "91711": "Executive Order 13694 (Cyber)",
         "91870": "Executive Order 13848 (Election)", "92049": "Executive Order 14024 (Russia)"}
ENTRY_BASES = {"1001": ["92049"], "1002": ["92049"], "1003": ["91870"], "1004": ["91870"], "1005": ["91870", "92049"],
               "1006": ["91870"], "1009": ["92049"], "1010": ["91870"], "1011": ["1828", "91870"],
               "1012": ["91711", "91870"], "1013": ["91870", "92049"]}


def q(v: str) -> str:
    return v if v == N else '"' + v + '"'


def sdn_csv() -> bytes:
    rows = [",".join([uid, q(name), kind if kind == N else q(kind), q(prog)] + [N] * 8) for uid, name, kind, prog in SDN]
    return ("\r\n".join(rows) + "\r\n").encode("utf-8")


def alt_csv() -> bytes:
    return ("\r\n".join(",".join([a, b, q(c), q(d), N]) for a, b, c, d in ALT) + "\r\n").encode("utf-8")


def add_csv() -> bytes:
    return ("\r\n".join(",".join([a, b, c, q(d), q(e), N]) for a, b, c, d, e in ADD) + "\r\n").encode("utf-8")


def advanced_zip() -> bytes:
    ns = "https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/ADVANCED_XML"
    entries = []
    for i, (uid, day) in enumerate(DATES.items()):
        y, m, d = (int(x) for x in day.split("-"))
        events = "".join(f'<EntryEvent ID="{8000 + 100 * j + i}" EntryEventTypeID="1" LegalBasisID="{b}">'
                         f"<Date CalendarTypeID=\"1\"><Year>{y}</Year><Month>{m}</Month><Day>{d}</Day></Date>"
                         f"</EntryEvent>" for j, b in enumerate(ENTRY_BASES.get(uid, ["1"])))
        entries.append(f'<SanctionsEntry ID="{9000 + i}" ProfileID="{uid}" ListID="1550">{events}</SanctionsEntry>')
    bases = "".join(f'<LegalBasis ID="{k}" LegalBasisShortRef="{v}" LegalBasisTypeID="1" SanctionsProgramID="1">'
                    f"{v}</LegalBasis>" for k, v in BASES.items())
    xml = (f'<?xml version="1.0" encoding="utf-8"?><Sanctions xmlns="{ns}"><ReferenceValueSets><LegalBasisValues>'
           f"{bases}</LegalBasisValues></ReferenceValueSets><SanctionsEntries>"
           + "".join(entries) + "</SanctionsEntries></Sanctions>")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(zipfile.ZipInfo("SDN_ADVANCED.XML", (2026, 11, 29, 0, 0, 0)), xml)
    return buf.getvalue()


# The EU file: (logicalId, subject type, names (first is strong), designationDate, [(programme, publication date of the
# last act that amended the entry under it)], [publication dates of the acts its names cite], country). An entry with
# no designationDate, and one whose own act is an amendment of a year later, are both in the official file.
EU = [
    ("2001", "enterprise", ["Social Design Agency (Агентство социального проектирования)"], "2023-07-28",
     [("UKR", "2023-07-28"), ("RUSDA", "2026-11-16")], [], "RU"),
    ("2002", "enterprise", ["Example Hybrid Media Group"], "2025-05-20", [("RUSDA", "2025-05-20")], [], "RU"),
    ("2003", "person", ["Testperson Epsilon"], "2025-05-20", [("RUSDA", "2025-07-15")], ["2025-05-20"], "RU"),
    ("2004", "person", ["Testperson Zeta", "Testalias Eta"], None, [("RUSDA", "2025-05-20")], [], "RU"),
    ("2005", "enterprise", ["Structura National Technologies"], "2023-07-28", [("UKR", "2024-09-13")],
     ["2023-07-28"], "RU"),
    ("2006", "enterprise", ["Example Bank"], "2022-02-25", [("RUS", "2022-02-25")], [], "RU"),
    ("2007", "enterprise", ["Dialog"], "2019-01-08", [("IRN", "2019-01-08")], [], "IR"),
]


def eu_xml() -> bytes:
    from xml.sax.saxutils import quoteattr
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<export xmlns="http://eu.europa.ec/fpi/fsd/export" generationDate="2026-11-28T18:00:00.000+01:00" '
           'globalFileId="999">']
    for lid, kind, names, listed, regs, cited, cc in EU:
        date = f'designationDate="{listed}" ' if listed else ""
        out.append(f'<sanctionEntity {date}designationDetails="" unitedNationId="" '
                   f'euReferenceNumber="EU.{lid}.1" logicalId="{lid}">')
        out.append("<remark>Constructed for a test.</remark>")
        for i, (prog, day) in enumerate(regs):
            n = f"{day[:4]}/{lid}{i}"
            out.append(f'<regulation regulationType="amendment" organisationType="council" publicationDate="{day}" '
                       f'entryIntoForceDate="{day}" numberTitle="{n} (OJ L)" programme="{prog}" logicalId="{lid}{i}">'
                       f"<publicationUrl>https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:3{day[:4]}R{lid}{i}"
                       "</publicationUrl></regulation>")
        out.append(f'<subjectType code="{kind}" classificationCode="{"P" if kind == "person" else "E"}"/>')
        acts = "".join(f'<regulationSummary regulationType="amendment" publicationDate="{day}" '
                       f'numberTitle="{day[:4]}/{lid}9 (OJ L)" publicationUrl="https://eur-lex.europa.eu/legal-content/'
                       f'EN/TXT/?uri=CELEX:3{day[:4]}R{lid}9"/>' for day in cited)
        for i, nm in enumerate(names):
            out.append(f'<nameAlias firstName="" middleName="" lastName="" wholeName={quoteattr(nm)} function="" '
                       f'gender="" title="" nameLanguage="" strong="{"true" if i == 0 else "false"}" '
                       f'regulationLanguage="en" logicalId="{lid}{i}">{acts}</nameAlias>')
        out.append(f'<address city="Example" street="" poBox="" zipCode="" region="" place="" asAtListingTime="false" '
                   f'countryIso2Code="{cc}" countryDescription="" logicalId="{lid}9"/>')
        out.append("</sanctionEntity>")
    out.append("</export>")
    return ("\n".join(out) + "\n").encode("utf-8")


FILES = {"ofac_sdn.csv": (sanctions.OFAC_SDN_CSV, sdn_csv), "ofac_alt.csv": (sanctions.OFAC_ALT_CSV, alt_csv),
         "ofac_add.csv": (sanctions.OFAC_ADD_CSV, add_csv),
         "ofac_sdn_advanced.zip": (sanctions.OFAC_ADVANCED_ZIP, advanced_zip),
         "eu_fsf.xml": (sanctions.EU_XML, eu_xml)}


def main() -> None:
    mpath = FIX / "MANIFEST.json"
    manifest = json.loads(mpath.read_text(encoding="utf-8"))
    for name, (url, make) in FILES.items():
        (FIX / name).write_bytes(make())
        manifest["files"][name] = {"url": url, "fetched_at": None, "sha256_full": None, "bytes_full": None,
                                   "cut": "constructed in the official file's layout by tests/make_sanctions_fixtures.py; "
                                          "every person, other organisation and date is made up"}
    mpath.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
