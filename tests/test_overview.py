"""What the page says about the register as a whole (undertow/overview.py): every word follows the numbers."""
from __future__ import annotations

import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "doctrine" / "kit" / "python"), str(ROOT / "tests")]
import page_render  # noqa: E402
from test_page_render import snapshot, text  # noqa: E402
from undertow import baseline, google, overview  # noqa: E402

LISTED = "These are the takedowns that Google chose to list, and one campaign can have several."


def base(**quarters) -> dict:
    """A baseline with Google's periods only: q1_2026=(all, linked to Russia, no linked country), closed unless said."""
    periods = []
    for name, (items, russia, none, *still_open) in sorted(quarters.items(), key=lambda kv: (kv[0][3:], kv[0])):
        origin = {"RU": russia, "none": none, "IR": items - russia - none}
        periods.append({"key": f"{name[3:]}-Q{name[1]}", "items": items, "closed": not still_open,
                        "origin": {c: n for c, n in origin.items() if n}})
    return {"dismantled": {"google": {"periods": periods}}}


class Finding(unittest.TestCase):
    def said(self, **quarters) -> tuple[str, str]:
        f = overview.finding(base(**quarters))
        return f["text"], f["limit"]

    def test_a_rise(self):
        """The counts of 2025 and 2026 as Google's bulletins give them."""
        f = overview.finding(base(q1_2025=(41, 21, 1), q2_2025=(28, 14, 0), q3_2025=(58, 31, 3), q4_2025=(52, 28, 0),
                                  q1_2026=(91, 26, 9), q2_2026=(158, 28, 78), q3_2026=(93, 23, 18)))
        self.assertEqual(f["text"], "Google listed 342 takedowns of influence campaigns for the first three quarters of 2026, up "
                                    "from 127 for the same quarters of 2025. The number it linked to Russia rose less, from 66 "
                                    "to 77.")
        self.assertEqual(f["limit"], LISTED + " Part of the rise comes from takedowns that Google did not link to a country "
                                              "(105 of the 342, against 4 of the 127).")
        self.assertEqual({k: f[k] for k in ("publisher", "year", "quarters", "takedowns", "linked_to_russia", "no_linked_country")},
                         {"publisher": "google", "year": 2026, "quarters": [1, 2, 3], "takedowns": {"now": 342, "before": 127},
                          "linked_to_russia": {"now": 77, "before": 66}, "no_linked_country": {"now": 105, "before": 4}})

    def test_a_fall(self):
        self.assertEqual(self.said(q1_2025=(1200, 40, 6), q1_2026=(1000, 20, 5)), (
            "Google listed 1,000 takedowns of influence campaigns for the first quarter of 2026, down from 1,200 for the same "
            "quarter of 2025. The number it linked to Russia fell from 40 to 20.",
            LISTED + " Google did not link 5 of the 1,000 to a country, against 6 of the 1,200 a year earlier."))

    def test_a_single_takedown(self):
        self.assertEqual(self.said(q1_2025=(3, 1, 0), q1_2026=(1, 0, 0)), (
            "Google listed 1 takedown of an influence campaign for the first quarter of 2026, down from 3 for the same quarter "
            "of 2025. The number it linked to Russia fell from 1 to 0.",
            LISTED + " Google linked each takedown to a country."))

    def test_a_level_count(self):
        self.assertEqual(self.said(q1_2025=(20, 5, 2), q2_2025=(10, 5, 0), q1_2026=(10, 4, 0), q2_2026=(20, 6, 2)), (
            "Google listed 30 takedowns of influence campaigns for the first two quarters of 2026, as many as for the same "
            "quarters of 2025. The number it linked to Russia stayed at 10.",
            LISTED + " Google did not link 2 of the 30 to a country, against 2 of the 30 a year earlier."))

    def test_a_whole_year(self):
        year = {f"q{q}_2025": (10, 2, 0) for q in (1, 2, 3, 4)} | {f"q{q}_2026": (20, 8, 0) for q in (1, 2, 3, 4)}
        self.assertEqual(self.said(**year), (
            "Google listed 80 takedowns of influence campaigns for 2026, up from 40 for 2025. The number it linked to Russia rose "
            "from 8 to 32.",
            LISTED + " Google linked each takedown to a country."))

    def test_russia_against_the_change_of_all(self):
        """"Less" stands only where both counts moved the same way and Russia's moved by the smaller share."""
        for was, now, said in (((100, 50, 0), (150, 60, 0), "rose less, from 50 to 60."),
                               ((100, 50, 0), (150, 75, 0), "rose from 50 to 75."),
                               ((100, 10, 0), (150, 30, 0), "rose from 10 to 30."),
                               ((100, 50, 0), (150, 40, 0), "fell from 50 to 40."),
                               ((100, 50, 0), (50, 40, 0), "fell less, from 50 to 40."),
                               ((100, 10, 0), (50, 20, 0), "rose from 10 to 20."),
                               ((100, 0, 0), (150, 5, 0), "rose from 0 to 5."),
                               ((100, 5, 0), (50, 0, 0), "fell from 5 to 0.")):
            with self.subTest(was=was, now=now):
                self.assertTrue(self.said(q1_2025=was, q1_2026=now)[0].endswith("The number it linked to Russia " + said))
        self.assertTrue(self.said(q1_2025=(9, 0, 0), q1_2026=(9, 0, 0))[0].endswith(
            "It linked none of them to Russia in either year."))

    def test_the_limit_follows_the_entries_without_a_country(self):
        for was, now, said in (
                ((20, 5, 0), (30, 5, 10), " The whole rise comes from takedowns that Google did not link to a country (10 of "
                                          "the 30, against none of the 20)."),
                ((20, 5, 1), (30, 5, 12), " The whole rise comes from takedowns that Google did not link to a country (12 of "
                                          "the 30, against 1 of the 20)."),
                ((20, 5, 4), (30, 5, 2), " Google did not link 2 of the 30 to a country, against 4 of the 20 a year earlier."),
                ((20, 5, 4), (30, 5, 0), " Google linked each takedown to a country. The year before, it did not link 4 of the "
                                         "20 to one.")):
            with self.subTest(was=was, now=now):
                self.assertEqual(self.said(q1_2025=was, q1_2026=now)[1], LISTED + said)

    def test_no_finding_while_a_quarter_is_missing(self):
        full = {f"q{q}_{y}": (10, 2, 0) for y in (2025, 2026) for q in (1, 2, 3)}
        self.assertIsNotNone(overview.finding(base(**full)))
        for gone in full:
            if gone != "q3_2026":
                self.assertIsNone(overview.finding(base(**{k: v for k, v in full.items() if k != gone})), gone)
        # Without the newest quarter the comparison is the first two quarters, and a quarter still being filled is no quarter yet.
        for f in ({k: v for k, v in full.items() if k != "q3_2026"}, full | {"q3_2026": (10, 2, 0, "open")}):
            self.assertEqual(overview.finding(base(**f))["quarters"], [1, 2])
        self.assertIsNone(overview.finding(base(**full | {"q2_2026": (10, 2, 0, "open")})))
        for nothing in ({}, {"dismantled": {}}, {"dismantled": {"google": None}}, base()):
            self.assertIsNone(overview.finding(nothing))

    def test_it_is_read_from_the_baseline_the_build_makes(self):
        """The counts register, the two recorded pages and a first quarter in the counts of its page give the finding. The
        recorded pages alone do not, since the first quarter of 2026 is missing from them."""
        fixtures = ROOT / "tests" / "fixtures"
        pages = [google.parse_page((fixtures / f"google_q{q}_2026.html").read_bytes(), 2026, q) for q in (2, 3)]
        recs = google.build_records(pages, {(2026, q): google.PAGE_URL.format(q=q, y=2026) for q in (2, 3)})
        self.assertIsNone(overview.finding(baseline.build(recs, date(2026, 12, 30))))
        first = [{"key": f"google:q1:{i}", "publisher": "google", "lane": "google", "disclosed_at": "2026-05-08T00:00:00Z",
                  "origin": ["RU"] if i < 26 else ["IR"] if i < 82 else [], "disclosure": {"id": "google:2026-q1"}}
                 for i in range(91)]
        f = overview.finding(baseline.build(first + recs, date(2026, 12, 30)))
        self.assertEqual([tuple(f[k].values()) for k in ("takedowns", "linked_to_russia", "no_linked_country")],
                         [(342, 127), (77, 66), (105, 4)])


def feed_of(*marks) -> dict:
    return {"features": [{"properties": {"human_review": m}} for m in marks]}


class Review(unittest.TestCase):
    def test_every_mark_other_than_none_is_a_reading(self):
        for marks, read in ((("none",) * 3, 0), (("none", "sampled", "full"), 2), ((), 0)):
            r = overview.review(feed_of(*marks), [])
            self.assertEqual((r["read"], r["total"], r["machine_read_twice"]), (read, len(marks), []))

    def test_rows_read_twice_by_machine_are_named_until_an_analyst_has_read_them(self):
        def rows(publisher, reviewed_by, checked_by):
            return [{"publisher": publisher, "register": {"reviewed_by": reviewed_by, "checked_by": checked_by}}] * 2
        twice = rows("eeas", "machine-read", "a second machine reading")
        for recs, want in ((twice + rows("anthropic", "machine-read", "a second machine reading"), ["anthropic", "eeas"]),
                           (twice + rows("anthropic", "tic-analyst", "an analyst"), ["eeas"]),
                           (twice + rows("anthropic", "machine-read", None), ["eeas"]),
                           ([{"publisher": "meta"}], [])):
            self.assertEqual(overview.review(feed_of(), recs)["machine_read_twice"], want)


@unittest.skipUnless(page_render.NODE, "Node is not installed")
class OpeningOfThePage(unittest.TestCase):
    """The page prints the finding as the build wrote it, with its limit directly after it."""
    ACTIVITY = {"state": "active", "reporter_name": "DFRLab", "operation_name": "Pravda", "last_report": "2026-12-22",
                "quiet_after_days": 180}

    def reading(self, **over) -> str:
        return text(page_render.draw(snapshot(**over), None)["reading"])

    def test_the_finding_opens_the_reading_and_its_limit_follows(self):
        f = overview.finding(base(q1_2025=(41, 21, 1), q1_2026=(1091, 26, 9)))
        out = page_render.draw(snapshot(finding=f), None)["reading"]
        self.assertTrue(text(out).startswith(f"Today’s reading {f['text']} {f['limit']} "))
        self.assertIn("Google listed <b>1,091</b> takedowns of influence campaigns", out)

    def test_then_the_state_of_the_register_in_short(self):
        from test_page_render import item
        quiet = self.ACTIVITY | {"state": "quiet"}
        items = [item(), item("dfrlab", activity=self.ACTIVITY), item("dfrlab", activity=quiet), item("dfrlab", activity=quiet)]
        self.assertEqual(self.reading(items=items, finding=None),
                         "Today’s reading 1 of the 3 reported activities tracked here had a report in the last 180 days. The "
                         "newest takedown disclosure is OpenAI's, 15 Dec 2026.")
        self.assertIn("None of the 2 reported activities", self.reading(items=items[2:], finding=None))

    def test_a_page_without_a_finding_or_items_still_draws(self):
        self.assertEqual(self.reading(items=[], finding=None), "")

    def test_the_method_says_how_many_items_an_analyst_has_read(self):
        for review, said in (
                ({"read": 0, "total": 1537, "machine_read_twice": ["anthropic", "eeas"]},
                 "An analyst has read 0 of the 1,537 items in the feed against their source. The Anthropic and EEAS rows were "
                 "entered and read a second time by machine."),
                ({"read": 9, "total": 537, "machine_read_twice": []},
                 "An analyst has read 9 of the 537 items in the feed against their source, in full or in part."),
                (None, "")):
            self.assertEqual(page_render.draw(snapshot(review=review), None)["review-n"], said)

    def test_the_watch_register_says_how_many_rows_were_checked(self):
        from test_page_render import item
        rows = [item("watch", activity=self.ACTIVITY | {"checked_by": who}) for who in (None, None, "an analyst")]
        lanes = {"lanes": {"watch": {"status": "ok"}}, "extra": {"watch": {"rows": 3}}}
        self.assertIn("3 rows, entered by hand after an analyst's review; a check of the row against its report is recorded for "
                      "1 of them", text(page_render.draw(snapshot(items=rows, **lanes), None)["lanes"]))


if __name__ == "__main__":
    unittest.main()
