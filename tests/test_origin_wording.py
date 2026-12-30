"""What an origin says: the country the publisher ties an operation to. Google's bulletin says only "linked to", so its
entries carry no place for the operators and no stated level (offline, the recorded Q3 2026 bulletin)."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "doctrine" / "kit" / "python")]
from undertow import analysis, baseline, feed, google, stix, text  # noqa: E402

WHEN = "2026-12-30T00:00:00Z"
LOCATION = re.compile(r"where the operators were", re.I)


def google_records():
    page = google.parse_page((ROOT / "tests" / "fixtures" / "google_q3_2026.html").read_bytes(), 2026, 3)
    recs = google.build_records([page], {(2026, 3): google.PAGE_URL.format(q=3, y=2026)})
    analysis.assess(recs)
    return recs


class OriginWording(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.recs = google_records()
        cls.linked = [r for r in cls.recs if r["origin"]]

    def test_google_states_no_level(self):
        self.assertTrue(self.linked)
        self.assertLess(len(self.linked), len(self.recs))    # some entries name no country
        self.assertEqual({r["origin_level"] for r in self.recs}, {"none stated"})
        for r in self.linked:
            self.assertRegex(r["origin_wording"], r"^linked to ")

    def test_google_text_calls_the_country_a_link(self):
        for r in self.recs:
            s = feed.summary(r)
            self.assertNotRegex(s, LOCATION)
            if r["origin"]:
                self.assertIn("Google links it to ", s)
                self.assertIn("states no level of confidence", s)
                self.assertIn("does not say where the operators worked", s)
                self.assertNotIn("Origin as Google states it", s)
            else:
                self.assertIn("No origin stated.", s)
            self.assertRegex(s, r"never a finding of who directed it\.$")

    def test_confidence_scope_names_a_country_not_a_place(self):
        scope = self.linked[0]["confidence"]["confidence_basis"]["scope"]
        self.assertEqual(scope, "origin: the country the publishers tie the operation to (not who directed it)")

    def test_stix_relates_google_and_does_not_place_it(self):
        b = stix.build_bundle(self.linked[:6], WHEN)
        self.assertEqual(stix.validate(b), [])
        to_place = [o for o in b["objects"] if o["type"] == "relationship" and o["target_ref"].startswith("location--")]
        self.assertEqual({o["relationship_type"] for o in to_place}, {"related-to"})
        self.assertEqual(len(to_place), sum(len(r["origin"]) for r in self.linked[:6]))
        for o in to_place:
            self.assertRegex(o["description"], r'^Google: "linked to ')
        camps = [o for o in b["objects"] if o["type"] == "campaign"]
        self.assertEqual({c["x_tic_origin_level_stated"] for c in camps}, {"none stated"})

    def test_stix_keeps_originates_from_for_a_stated_origin(self):
        r = dict(self.linked[0], key="tiktok:test", lane="tiktok", publisher="tiktok", origin_level="moderate",
                 origin_wording="operated from Russia")
        b = stix.build_bundle([r], WHEN)
        rels = [o["relationship_type"] for o in b["objects"]
                if o["type"] == "relationship" and o["target_ref"].startswith("location--")]
        self.assertEqual(rels, ["originates-from"] * len(r["origin"]))

    def test_enforcement_items_name_the_link(self):
        for pub, want in (("google", "countries Google links the campaigns to"),
                          ("meta", "countries Meta ties the operations to")):
            period = {"key": "2026-q3", "period": "Q3 2026 bulletin", "items": 9, "outside": "above", "closed": True,
                      "origin": {"RU": 9}, "trailing": {"min": 1, "max": 4, "mean": 2.0, "periods": 8}}
            layer = {"grain": "test", "flag_rate": 0.5, "rated_unusual": False, "outside": 1, "rated": 2,
                     "periods": [period]}
            rec = dict(self.linked[0], publisher=pub, lane=pub, period="2026-07")
            keep = baseline._period
            baseline._period = lambda r: ("2026-q3", "Q3 2026 bulletin")
            try:
                feats = feed.enforcement_features({"dismantled": {pub: layer}}, [rec], WHEN)
            finally:
                baseline._period = keep
            s = feats[0]["properties"]["summary"]
            self.assertIn(want, s)
            self.assertIn("never a finding of who directed it", s)
            self.assertNotRegex(s, LOCATION)

    def test_czech_republic_is_a_country(self):
        self.assertEqual(text.country_code("Czech Republic"), "CZ")
        self.assertEqual(text.country_code("Czechia"), "CZ")

    def test_published_text_makes_no_location_claim(self):
        for name in ("README.md", "site_src/index.html", "doctrine/confidence-mapping.md", "doctrine/assumptions.json",
                     "doctrine/requirements.json"):
            self.assertNotRegex((ROOT / name).read_text(encoding="utf-8"), LOCATION, name)
        for name in ("assumptions.json", "requirements.json"):
            json.loads((ROOT / "doctrine" / name).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
