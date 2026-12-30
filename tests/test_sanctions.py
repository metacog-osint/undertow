"""The OFAC and EU sanctions lanes on constructed list files (tests/make_sanctions_fixtures.py): organisations only."""
import json
import shutil
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT))

import test_undertow as T  # noqa: E402
from undertow import sanctions, stix  # noqa: E402

cli = T.cli
FIX = ROOT / "tests" / "fixtures"
PEOPLE = ["TESTPERSON", "Alpha", "Beta", "Gamma", "TESTALIAS", "Delta", "EXAMPLEVICH", "Testperson", "Epsilon", "Zeta",
          "Testalias", "Eta"]


def entries():
    sdn = sanctions.parse_sdn_csv((FIX / "ofac_sdn.csv").read_text(encoding="utf-8"))
    alt = sanctions.parse_alt_csv((FIX / "ofac_alt.csv").read_text(encoding="utf-8"))
    add = sanctions.parse_add_csv((FIX / "ofac_add.csv").read_text(encoding="utf-8"))
    advanced = sanctions.parse_sdn_advanced((FIX / "ofac_sdn_advanced.zip").read_bytes())
    return sanctions.ofac_entries(sdn, alt, add, advanced)


class Countries(unittest.TestCase):
    def test_address_country_names_map_to_codes(self):
        e = sanctions.ofac_entries({"1": {"type": "entity", "name": "X", "programmes": ["RUSSIA-EO14024"]}}, {},
                                   {"1": ["Pakistan", "Seychelles", "Sudan", "Central African Republic"]}, {})[0]
        self.assertEqual(e["countries"], ["CF", "PK", "SC", "SD"])

    def test_actor_country_only_iso_codes(self):
        from undertow import feed
        for countries, want in ((["Atlantis"], None), (["PK"], "PK"), (["PK", "SD"], None), ([], None)):
            r = {"publisher": "ofac", "orgs": [], "designation": {"printed_name": "X", "programmes": ["P"],
                                                                   "countries": countries}}
            self.assertEqual(feed.actors(r, "s")[0]["country"], want, countries)


class Parse(unittest.TestCase):
    def test_sdn_csv_types_and_programmes(self):
        sdn = sanctions.parse_sdn_csv((FIX / "ofac_sdn.csv").read_text(encoding="utf-8"))
        self.assertEqual(sdn["1001"]["type"], "entity")
        self.assertEqual(sdn["1004"]["type"], "individual")
        self.assertEqual(sdn["1010"]["type"], "vessel")
        self.assertEqual(sdn["1003"]["programmes"], ["ELECTION-EO13848", "IRGC"])

    def test_dates_legal_bases_and_countries(self):
        by = {e["id"]: e for e in entries()}
        self.assertEqual(by["1001"]["listed"], "2024-03-20")
        self.assertEqual(by["1001"]["legal_bases"], ["Executive Order 14024 (Russia)"])
        self.assertEqual((by["1011"]["listed"], by["1011"]["legal_bases"]),
                         ("2007-10-25", ["Executive Order 13224 (Terrorism)", "Executive Order 13848 (Election)"]))
        self.assertEqual(by["1003"]["countries"], ["IR"])
        self.assertIn("AGENTSTVO SOTSIALNOGO PROEKTIROVANIYA", by["1001"]["aliases"])

    def test_advanced_xml_without_dates_is_refused(self):
        import io
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("SDN_ADVANCED.XML", "<Sanctions><SanctionsEntries/></Sanctions>")
        with self.assertRaises(ValueError):
            sanctions.parse_sdn_advanced(buf.getvalue())


class Select(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kept, cls.counts = sanctions.select("ofac", entries())
        cls.by = {e["id"]: e for e in cls.kept}

    def test_keeps_programme_and_matched_organisations_only(self):
        self.assertEqual(sorted(self.by), ["1001", "1002", "1003", "1011", "1012", "1013"])
        self.assertEqual(self.by["1001"]["org"], "Social Design Agency")
        self.assertEqual(self.by["1002"]["org"], "ANO Dialog")
        self.assertIsNone(self.by["1003"]["org"])
        self.assertEqual(self.by["1003"]["influence_programmes"], ["ELECTION-EO13848"])

    def test_a_name_match_needs_the_programme_the_table_gives(self):
        # "DIALOG LLC" in Russia normalises to the same name as ANO Dialog, but is listed under another programme.
        self.assertNotIn("1008", self.by)
        self.assertIsNone(sanctions.match_org("ofac", ["ANO Dialog"], ["RU"], ["UKRAINE-EO13660"]))
        self.assertIsNone(sanctions.match_org("ofac", ["ANO Dialog"], ["DE"], ["RUSSIA-EO14024"]))
        self.assertEqual(sanctions.match_org("ofac", ["ANO DIALOG"], [], ["RUSSIA-EO14024"]), "ANO Dialog")

    def test_people_are_counted_never_kept(self):
        # Two people first listed on 31 Dec 2024 carry the election programme. One also has another legal basis that
        # was in force that day, so the list does not show that the election programme dates from then.
        self.assertEqual(self.counts["individuals"], {"2024-12-31|ELECTION-EO13848": 1, "undated|ELECTION-EO13848": 1})
        self.assertEqual(self.counts["individuals_first_listed"], {"2024-12-31|ELECTION-EO13848": 2})
        self.assertEqual(self.counts["withheld_personal_business"], 1)
        self.assertFalse(any(e["type"] == "individual" for e in self.kept))

    def test_records_add_no_origin_and_keep_operations_apart(self):
        recs = {r["key"]: r for r in sanctions.build_records("ofac", self.kept, self.counts)}
        sda = recs["ofac:1001"]
        self.assertEqual(sda["named_operations"], [])
        self.assertEqual(sda["origin"], [])
        self.assertIn("doppelganger", sda["operations_via_org"])
        self.assertEqual(sda["url"], "https://ofac.treasury.gov/recent-actions/20240320")
        self.assertEqual(recs["ofac:1003"]["designation"]["individuals_same_day"], 1)
        self.assertEqual(recs["ofac:1003"]["designation"]["basis"], "programme")


class ProgrammeDates(unittest.TestCase):
    """A list gives one day for an entry, its first listing, and does not date each programme on it."""

    @classmethod
    def setUpClass(cls):
        kept, counts = sanctions.select("ofac", entries())
        cls.recs = {r["key"]: r for r in sanctions.build_records("ofac", kept, counts)}

    def test_no_row_is_designated_under_an_order_that_did_not_exist_yet(self):
        starts = {p: s["day"] for p, s in sanctions.config()["ofac"]["starts"].items()}
        self.assertEqual(starts["ELECTION-EO13848"], "2018-09-12")
        for r in self.recs.values():
            d = r["designation"]
            for p in d["influence_programmes"]:
                self.assertFalse(d["designated"] and d["designated"] < starts[p], r["key"])

    def test_first_listed_before_the_order(self):
        r = self.recs["ofac:1011"]
        self.assertEqual((r["designation"]["designated"], r["designation"]["first_listed"]), (None, "2007-10-25"))
        self.assertIsNone(r["designation"]["individuals_same_day"])
        self.assertEqual(r["title"], "OFAC: EXAMPLE OLDER CORPS is listed under ELECTION-EO13848 (on the list since 25 Oct 2007)")
        text = sanctions.summary(r)
        self.assertIn("first listed EXAMPLE OLDER CORPS on 25 Oct 2007. The list now has it under E.O. 13848 (foreign "
                      "interference in a United States election) and under another programme (SDGT). It does not say "
                      "when each programme was added. E.O. 13848 is dated 12 Sep 2018, so that programme was added "
                      "later.", text)
        self.assertNotIn("designated EXAMPLE", text)
        # The item's date is the first listing's, and the notice linked is that day's.
        self.assertEqual(r["disclosed_at"], "2007-10-25T00:00:00Z")
        self.assertEqual(r["url"], "https://ofac.treasury.gov/recent-actions/20071025")

    def test_another_basis_could_explain_the_day(self):
        r = self.recs["ofac:1012"]
        self.assertIsNone(r["designation"]["designated"])
        text = sanctions.summary(r)
        self.assertIn("first listed EXAMPLE CONTENT COMPANY LLC on 15 Apr 2021", text)
        self.assertNotIn("is dated", text)

    def test_the_day_is_the_programmes_when_nothing_else_explains_it(self):
        # The only legal basis is the election order, whatever else the entry is tagged with.
        self.assertEqual(self.recs["ofac:1003"]["designation"]["designated"], "2024-12-31")
        self.assertIn("designated EXAMPLE ELECTION MEDIA CENTER on 31 Dec 2024 under E.O. 13848",
                      sanctions.summary(self.recs["ofac:1003"]))
        self.assertIn("At least 1 individual was designated the same day under the same programme",
                      sanctions.summary(self.recs["ofac:1003"]))
        # E.O. 14024 is of April 2021 and cannot explain a listing of October 2020.
        self.assertEqual(self.recs["ofac:1013"]["designation"]["designated"], "2020-10-22")

    def test_without_legal_bases_the_other_programmes_count(self):
        e = {"listed": "2024-12-31", "programmes": ["ELECTION-EO13848", "IRGC"]}
        self.assertIsNone(sanctions.designated_on("ofac", e, "ELECTION-EO13848"))
        self.assertEqual(sanctions.designated_on("ofac", {**e, "programmes": ["ELECTION-EO13848"]}, "ELECTION-EO13848"),
                         "2024-12-31")
        self.assertIsNone(sanctions.designated_on("ofac", {**e, "listed": None}, "ELECTION-EO13848"))
        # A programme whose order is not among the entry's legal bases is not dated by the entry.
        self.assertIsNone(sanctions.designated_on("ofac", {**e, "programmes": ["ELECTION-EO13848"], "legal_bases":
                                                           ["Executive Order 13694 (Cyber)"]}, "ELECTION-EO13848"))

    def test_order_numbers(self):
        for label, want in (("ELECTION-EO13848", "13848"), ("Executive Order 13848 (Election)", "13848"),
                            ("CAATSA - Section 224", None), ("CYBER2", None), (None, None)):
            self.assertEqual(sanctions.order(label), want, label)


class EU(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.generated, cls.entries = sanctions.parse_eu_xml((FIX / "eu_fsf.xml").read_bytes())
        cls.kept, cls.counts = sanctions.select("eusanctions", cls.entries)
        cls.recs = {r["key"]: r for r in sanctions.build_records("eusanctions", cls.kept, cls.counts)}

    def test_parse(self):
        by = {e["id"]: e for e in self.entries}
        self.assertEqual(self.generated[:10], "2026-11-28")
        self.assertEqual(by["2003"]["type"], "individual")
        self.assertEqual(by["2001"]["programmes"], ["RUSDA", "UKR"])
        self.assertEqual(by["2001"]["countries"], ["RU"])
        # The entry's own act is the last amendment. Its listing day is its designationDate, and the act of that day is
        # among the acts its names cite.
        self.assertEqual(by["2005"]["listed"], "2023-07-28")
        self.assertEqual(sorted(by["2005"]["acts"]), ["2023-07-28", "2024-09-13"])
        # Without a designationDate the earliest act the entry names gives the day.
        self.assertEqual(by["2004"]["listed"], "2025-05-20")

    def test_keeps_hybrid_regime_and_matched_organisations(self):
        self.assertEqual(sorted(self.recs), ["eusanctions:2001", "eusanctions:2002", "eusanctions:2005"])
        sda, hyb, stru = self.recs["eusanctions:2001"], self.recs["eusanctions:2002"], self.recs["eusanctions:2005"]
        # First listed in 2023 under another programme, before the hybrid regime existed: the item dates the listing and
        # does not say when the hybrid regime was added.
        self.assertEqual((sda["designation"]["designated"], sda["designation"]["first_listed"]), (None, "2023-07-28"))
        self.assertTrue(sda["url"].endswith("32023R20010"))
        self.assertIn("Decision (CFSP) 2024/2643 is dated 8 Oct 2024, so that programme was added later.",
                      sanctions.summary(sda))
        self.assertEqual(sda["orgs"][0]["name"], "Social Design Agency")
        self.assertEqual(hyb["designation"]["individuals_same_day"], 2)
        self.assertEqual(hyb["orgs"], [])
        # Matched by the name the EU prints, under the programme the table gives.
        self.assertEqual(stru["orgs"][0]["name"], "Struktura")
        self.assertEqual(stru["designation"]["basis"], "organisation")
        self.assertEqual(stru["designation"]["designated"], "2023-07-28")
        self.assertTrue(stru["url"].endswith("32023R20059"))
        self.assertEqual(stru["disclosure"]["title"], "2023/20059 (OJ L) (28 Jul 2023)")
        self.assertEqual(self.counts["individuals"], {"2025-05-20|RUSDA": 2})

    def test_bracketed_names_match_either_form(self):
        self.assertEqual(sanctions.match_org("eusanctions", ["Social Design Agency (Агентство социального проектирования)"],
                                             ["RU"], ["UKR"]), "Social Design Agency")
        self.assertIsNone(sanctions.match_org("eusanctions", ["Dialog"], ["IR"], ["IRN"]))

    def test_name_shown_is_english_in_latin_letters(self):
        ns = sanctions.EU_NS["e"]
        body = (f'<export xmlns="{ns}" generationDate="2026-01-01T00:00:00"><sanctionEntity logicalId="1" '
                'designationDate="2025-07-15"><subjectType code="enterprise"/>'
                '<nameAlias wholeName="Asociația Jurnaliștilor" nameLanguage="RO" strong="true" logicalId="10"/>'
                '<nameAlias wholeName="Example  Journalist Association" nameLanguage="EN" strong="true" logicalId="12"/>'
                '<nameAlias wholeName="АФА Media" nameLanguage="EN" strong="true" logicalId="11"/>'
                '</sanctionEntity></export>').encode("utf-8")
        _, entries = sanctions.parse_eu_xml(body)
        self.assertEqual(entries[0]["name"], "Example Journalist Association")
        self.assertEqual(sanctions._dmy("2025-07-05"), "5 Jul 2025")

    def test_notice_falls_back_to_the_list_page(self):
        for acts in ({"2025-05-20": {"url": None, "title": None}},
                     {"2025-07-15": {"url": "https://eur-lex.europa.eu/x", "title": "a later amendment"}}, {}):
            url, title = sanctions.eu_notice({"listed": "2025-05-20", "acts": acts})
            self.assertEqual(url, sanctions.EU_PAGE)


def no_extras(url: str, timeout: int = 60) -> bytes:
    if url != sanctions.OFAC_SDN_CSV and url.startswith(sanctions.OFAC_EXPORTS):
        raise urllib.error.HTTPError(url, 503, "down", {}, None)
    return T.getter(url, timeout)


class Lane(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="undertow-sanctions-"))
        cls.snap = cli.collect(root=cls.tmp, getter=T.getter, only=["ofac", "eusanctions"])
        cls.files = cli.build_site(root=cls.tmp)
        cls.feed = json.loads(cls.files["data/feed.geojson"])
        cls.stix = json.loads(cls.files["data/stix.json"])
        cls.items = [f["properties"] for f in cls.feed["features"]
                     if f["properties"]["operation"]["publisher"] in ("ofac", "eusanctions")]

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_lane_ok(self):
        st = self.snap["lanes"]["ofac"]
        self.assertEqual((st["status"], st["items"]), ("ok", 6))
        self.assertEqual(len(st["fetches"]), 4)
        st = self.snap["lanes"]["eusanctions"]
        self.assertEqual((st["status"], st["items"]), ("ok", 3))

    def test_no_person_reaches_a_published_file(self):
        text = "\n".join(self.files.values())
        for w in PEOPLE:
            self.assertNotIn(w, text)

    def test_items_carry_no_origin_or_confidence_and_lint(self):
        self.assertEqual(len(self.items), 9)
        for p in self.items:
            self.assertEqual(p["operation"]["origin"], [])
            self.assertIsNone(p.get("confidence"))
            self.assertEqual(p["operation"]["named_operations"], [])
            self.assertEqual(p["requirement_ids"], ["UT-PIR-4"])
            self.assertEqual(p["sources"][0]["grade"], "A1")
            self.assertEqual(p["us_person_data"], "organizations")
            self.assertTrue(p["actors"][0]["designations"])
            self.assertIn("not an origin and changes no confidence", p["summary"])
        sda = next(p for p in self.items if p["operation"]["key"] == "ofac:1001")
        self.assertIn("doppelganger", sda["operation"]["operations_via_org"])
        self.assertIn("Social Design Agency is listed by", sda["summary"])

    def test_stix_reports_not_campaigns(self):
        objs = self.stix["objects"]
        names = {o.get("name") for o in objs if o["type"] == "campaign"}
        self.assertFalse(any(n and n.startswith("OFAC:") for n in names))
        reps = [o for o in objs if o["type"] == "report" and o.get("x_tic_designation")]
        self.assertEqual(sorted(r["report_types"][0] for r in reps), ["identity"] * 5 + ["threat-actor"] * 4)
        # A report states a designation day only where the list shows one for the programme.
        by = {r["x_tic_designation"]["entry_id"]: r["x_tic_designation"] for r in reps}
        self.assertEqual(by["1003"]["designated"], "2024-12-31")
        self.assertNotIn("designated", by["1011"])
        self.assertEqual(by["1011"]["first_listed"], "2007-10-25")
        self.assertEqual(stix.validate(self.stix), [])
        ids = {o["id"]: o for o in objs}
        for r in reps:
            self.assertIn(ids[r["object_refs"][0]]["type"], ("identity", "threat-actor"))

    def test_lane_reads_on_without_the_other_files(self):
        tmp = Path(tempfile.mkdtemp(prefix="undertow-sanctions-"))
        try:
            snap = cli.collect(root=tmp, getter=no_extras, only=["ofac"])
            st, ex = snap["lanes"]["ofac"], snap["extra"]["ofac"]
            self.assertEqual(st["status"], "ok")
            self.assertEqual(len(ex["not_read"]), 3)
            recs = {r["key"]: r for r in snap["records"]["ofac"]}
            # Without ALT.CSV ANO Dialog is still matched on its printed name; without dates the notice is the index.
            self.assertIn("ofac:1002", recs)
            self.assertEqual(recs["ofac:1001"]["url"], sanctions.OFAC_RECENT)
            self.assertEqual(recs["ofac:1001"]["title"], "OFAC: Social Design Agency is listed under RUSSIA-EO14024")
            self.assertIn("the list gives no date for it", sanctions.summary(recs["ofac:1001"]))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_published_links_pass_the_leak_scan(self):
        out = self.tmp / "site"
        self.assertEqual(cli.leak_scan([p for p in out.rglob("*") if p.is_file() and p.suffix in (".json", ".geojson")]), [])


if __name__ == "__main__":
    unittest.main()
