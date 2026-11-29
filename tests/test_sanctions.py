"""The OFAC sanctions lane on constructed list files (tests/make_sanctions_fixtures.py): organisations only."""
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
PEOPLE = ["TESTPERSON", "Alpha", "Beta", "Gamma", "TESTALIAS", "Delta", "EXAMPLEVICH"]


def entries():
    sdn = sanctions.parse_sdn_csv((FIX / "ofac_sdn.csv").read_text(encoding="utf-8"))
    alt = sanctions.parse_alt_csv((FIX / "ofac_alt.csv").read_text(encoding="utf-8"))
    add = sanctions.parse_add_csv((FIX / "ofac_add.csv").read_text(encoding="utf-8"))
    dates = sanctions.parse_sdn_advanced_dates((FIX / "ofac_sdn_advanced.zip").read_bytes())
    return sanctions.ofac_entries(sdn, alt, add, dates)


class Parse(unittest.TestCase):
    def test_sdn_csv_types_and_programmes(self):
        sdn = sanctions.parse_sdn_csv((FIX / "ofac_sdn.csv").read_text(encoding="utf-8"))
        self.assertEqual(sdn["1001"]["type"], "entity")
        self.assertEqual(sdn["1004"]["type"], "individual")
        self.assertEqual(sdn["1010"]["type"], "vessel")
        self.assertEqual(sdn["1003"]["programmes"], ["ELECTION-EO13848", "IRGC"])

    def test_dates_and_countries(self):
        by = {e["id"]: e for e in entries()}
        self.assertEqual(by["1001"]["designated"], "2024-03-20")
        self.assertEqual(by["1003"]["countries"], ["IR"])
        self.assertIn("AGENTSTVO SOTSIALNOGO PROEKTIROVANIYA", by["1001"]["aliases"])

    def test_advanced_xml_without_dates_is_refused(self):
        import io
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("SDN_ADVANCED.XML", "<Sanctions><SanctionsEntries/></Sanctions>")
        with self.assertRaises(ValueError):
            sanctions.parse_sdn_advanced_dates(buf.getvalue())


class Select(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kept, cls.counts = sanctions.select("ofac", entries())
        cls.by = {e["id"]: e for e in cls.kept}

    def test_keeps_programme_and_matched_organisations_only(self):
        self.assertEqual(sorted(self.by), ["1001", "1002", "1003"])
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
        self.assertEqual(self.counts["individuals"], {"2024-12-31|ELECTION-EO13848": 2})
        self.assertEqual(self.counts["withheld_personal_business"], 1)
        self.assertFalse(any(e["type"] == "individual" for e in self.kept))

    def test_records_add_no_origin_and_keep_operations_apart(self):
        recs = {r["key"]: r for r in sanctions.build_records("ofac", self.kept, self.counts)}
        sda = recs["ofac:1001"]
        self.assertEqual(sda["named_operations"], [])
        self.assertEqual(sda["origin"], [])
        self.assertIn("doppelganger", sda["operations_via_org"])
        self.assertEqual(sda["url"], "https://ofac.treasury.gov/recent-actions/20240320")
        self.assertEqual(recs["ofac:1003"]["designation"]["individuals_same_day"], 2)
        self.assertEqual(recs["ofac:1003"]["designation"]["basis"], "programme")


def no_extras(url: str, timeout: int = 60) -> bytes:
    if url != sanctions.OFAC_SDN_CSV and url.startswith(sanctions.OFAC_EXPORTS):
        raise urllib.error.HTTPError(url, 503, "down", {}, None)
    return T.getter(url, timeout)


class Lane(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="undertow-sanctions-"))
        cls.snap = cli.collect(root=cls.tmp, getter=T.getter, only=["ofac"])
        cls.files = cli.build_site(root=cls.tmp)
        cls.feed = json.loads(cls.files["data/feed.geojson"])
        cls.stix = json.loads(cls.files["data/stix.json"])
        cls.items = [f["properties"] for f in cls.feed["features"] if f["properties"]["operation"]["publisher"] == "ofac"]

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_lane_ok(self):
        st = self.snap["lanes"]["ofac"]
        self.assertEqual((st["status"], st["items"]), ("ok", 3))
        self.assertEqual(len(st["fetches"]), 4)

    def test_no_person_reaches_a_published_file(self):
        text = "\n".join(self.files.values())
        for w in PEOPLE:
            self.assertNotIn(w, text)

    def test_items_carry_no_origin_or_confidence_and_lint(self):
        self.assertEqual(len(self.items), 3)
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
        self.assertEqual(sorted(r["report_types"][0] for r in reps), ["identity", "threat-actor", "threat-actor"])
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
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_published_links_pass_the_leak_scan(self):
        out = self.tmp / "site"
        self.assertEqual(cli.leak_scan([p for p in out.rglob("*") if p.is_file() and p.suffix in (".json", ".geojson")]), [])


if __name__ == "__main__":
    unittest.main()
