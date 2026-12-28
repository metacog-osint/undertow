"""The Anthropic register: what is in it, how a row becomes a record, and what the check refuses.

    python -m unittest tests.test_anthropic
"""
from __future__ import annotations

import copy
import json
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "doctrine" / "kit" / "python"))

from undertow import analysis, anthropic, baseline, evidence, feed, stix, targets, text  # noqa: E402

NOW = "2026-12-28T00:00:00Z"
SEPTEMBER = {"gtg-04001", "gtg-54002", "gtg-84005", "gtg-24015", "gtg-34001", "gtg-54006", "gtg-84006", "gtg-54004",
             "gtg-84002"}


class Register(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reg = anthropic.load_register()
        cls.records = anthropic.build_records(cls.reg)
        cls.by = {r["key"]: r for r in cls.records}

    def test_every_influence_case_is_in_and_nothing_else(self):
        self.assertEqual(anthropic.check_register(self.reg), [])
        by_report = {}
        for o in self.reg["operations"]:
            by_report.setdefault(o["report"], set()).add(o["id"])
        self.assertEqual(by_report, {"anthropic:2025-04": {"influence-as-a-service"}, "anthropic:2026-09": SEPTEMBER,
                                     "anthropic:2026-10": {"midterms-fake-news-site"},
                                     "anthropic:2026-12": {"gtg-23003"}})
        self.assertTrue(all(x["case"] and x["why"] for x in self.reg["left_out"]))

    def test_a_numbered_case_is_a_tracked_operation(self):
        tracked = {o["id"]: o for o in text.operations()}
        for o in self.reg["operations"]:
            if o.get("name"):
                self.assertEqual(tracked[o["id"]]["name"], o["name"])
                self.assertEqual(tracked[o["id"]].get("origin"), (o["origin"] or [None])[0], o["id"])

    def test_dates_and_links_are_the_reports(self):
        r = self.by["anthropic:sep-2026:gtg-54002"]
        self.assertEqual((r["disclosed_at"], r["disclosed_precision"], r["page"]), ("2026-09-10T00:00:00Z", "day", 47))
        self.assertTrue(all(x["url"].startswith(anthropic.HOST) for x in self.records))
        p = feed.feature(dict(r, corroborated_by=[], confidence=None), NOW)["properties"]
        self.assertEqual((p["event_start"], p["event_time_precision"]), ("2026-09-10T00:00:00Z", "day"))

    def test_no_handle_link_or_withheld_organisation(self):
        for r in self.records:
            blob = json.dumps(r, ensure_ascii=False)
            self.assertNotIn("[.]", blob)
            self.assertNotIn("withheld]", blob, r["key"])       # quotes are chosen to need nothing withheld

    def test_operator_and_linked_organisations_stay_apart(self):
        r = self.by["anthropic:sep-2026:gtg-84006"]
        self.assertEqual((r["origin"], r["origin_level"], r["orgs"]), ([], "none", []))
        self.assertEqual(len(r["linked_orgs"]), 2)
        roles = {a["name"]: (a["role"], a["actor_type"]) for a in feed.actors(r, "s")}
        self.assertEqual(roles["National Council of Resistance of Iran"], ("unknown", "political_group"))
        r = self.by["anthropic:sep-2026:gtg-34001"]
        kinds = {a["actor_type"] for a in feed.actors(r, "s") if a["name"] in {o["name"] for o in r["orgs"]}}
        self.assertEqual(kinds, {"government"})

    def test_disarm_reads_the_quoted_words(self):
        got = {d["id"]: d for d in self.by["anthropic:sep-2026:gtg-54002"]["disarm"]}
        self.assertEqual(got["T0098.001"]["phrase"], "fabricated news websites")
        self.assertEqual(got["T0097.102"]["page"], 49)

    def test_summary_gives_reach_as_the_publishers_rating(self):
        s = feed.summary(self.by["anthropic:sep-2026:gtg-54002"])
        self.assertIn("Anthropic rates its reach Category 2 of 6 on the Breakout Scale.", s)
        self.assertIn('in the report\'s words: approximately 70', s)
        self.assertNotIn("Breakout", feed.summary(self.by["anthropic:dec-2026:gtg-23003"]))

    def test_read_by_a_machine_until_an_analyst_has(self):
        r = self.records[0]
        self.assertEqual(targets.human_review(r), "none")
        done = dict(r, register=dict(r["register"], reviewed_by=targets.REVIEWED_BY))
        self.assertEqual(targets.human_review(done), "full")

    def test_counts_as_its_own_publisher(self):
        recs = copy.deepcopy(self.records)
        analysis.assess(recs)
        evidence.apply(recs)
        r = next(x for x in recs if x["key"].endswith("gtg-54004"))
        self.assertEqual(r["confidence"]["confidence"], "low")
        self.assertEqual(r["evidence_checklist"]["government"]["value"], "none")
        d = baseline.dismantled(recs, {"pages": []}, date(2026, 12, 28))["anthropic"]
        self.assertEqual([p["items"] for p in d["periods"]], [1, 9, 1, 1])
        self.assertTrue(all(p["closed"] and not p["ready"] for p in d["periods"]))

    def test_stix_validates(self):
        recs = copy.deepcopy(self.records)
        analysis.assess(recs)
        bundle = stix.build_bundle(recs, NOW)
        self.assertEqual(stix.validate(bundle), [])
        self.assertEqual(sum(o["type"] == "campaign" for o in bundle["objects"]), len(recs))

    def test_check_refuses_a_bad_row(self):
        def broken(**change):
            reg = copy.deepcopy(self.reg)
            reg["operations"][1].update(change)
            return " ".join(anthropic.check_register(reg))
        self.assertIn("unknown report", broken(report="anthropic:2020-01"))
        self.assertIn("disagree", broken(origin=[]))
        self.assertIn("ISO", broken(targets=["Malaysia"]))
        self.assertIn("1 to 6", broken(breakout_category=7))
        self.assertIn("link, handle or domain", broken(target_text="posted by @example_account"))
        self.assertIn("at least one behaviour", broken(behaviours=[]))


if __name__ == "__main__":
    unittest.main()
