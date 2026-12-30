"""The Meta lane on all 22 recorded network files: the figures that Meta's text states."""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures"
sys.path[:0] = [str(ROOT), str(ROOT / "doctrine" / "kit" / "python")]
from undertow import feed, meta, targets  # noqa: E402

README = (FIX / "meta_readme.md").read_text(encoding="utf-8")
FILES = {f.name[5:]: f.read_text(encoding="utf-8") for f in sorted(FIX.glob("meta_*.md")) if f.name != "meta_readme.md"}
NETWORKS = {name: meta.parse_network(md) for name, md in FILES.items()}
# The names of the files, shortened: h2-2026-iran-3 is meta-h2-2026-iran-cib-based-network-3.md.
SHORT = {re.sub(r"^meta-|-cib-based-network|-based-cib-network|\.md$", "", name): name for name in FILES}

# Read from each file's text: the followers of the Pages, of the Groups and of the Instagram accounts.
FOLLOWERS = {
    "h2-2026-russia": (64600, None, None), "h2-2026-russia-2": (200, None, 200), "h2-2026-russia-3": (15200, None, None),
    "h2-2026-israel": (32500, None, 248000), "h2-2026-iran": (None, None, 79400), "h2-2026-iran-2": (23600, None, 77200),
    "h2-2026-iran-3": (12800, 400, 4200), "h2-2026-france-and-spain": (184200, None, 5400),
    "h2-2026-ukraine-and-bulgaria": (None, None, 500), "h1-2026-russia-1": (30000, None, None),
    "h1-2026-russia-2": (238000, None, 36000), "h1-2026-pakistan": (64000, None, 5000), "h1-2026-china": (93000, None, None),
    "h1-2026-iran-1": (15, None, 41000), "h1-2026-iran-2": (4000, None, 34000), "h2-2025-moldova": (6300, 27400, 119400),
    "h2-2025-india": (102100, None, 74400), "h2-2025-poland": (49000, 1100, 2900), "h2-2025-belarus": (200, None, 3300)}


def flat(name: str) -> str:
    """A file's text as Meta prints it: on one line, without the link addresses."""
    return re.sub(r"\s+", " ", re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", FILES[name]))


def records() -> dict[str, dict]:
    recs = meta.build_records(meta.parse_readme(README), NETWORKS, {})
    targets.apply(recs)
    names = {f"meta:{name[:-3]}": short for short, name in SHORT.items()}
    return {names[r["key"]]: r for r in recs}


class Figures(unittest.TestCase):
    def test_each_audience_keeps_its_own_number_of_followers(self):
        recs = records()
        self.assertEqual(len(recs), 22)
        for short, want in FOLLOWERS.items():
            c = recs[short]["counts"]
            self.assertEqual(tuple(c.get(k) for k in ("page_followers", "group_followers", "instagram_account_followers")),
                             want, short)
            self.assertNotIn("followers", c)            # no single figure, and no sum
            for n in want:
                if n:
                    self.assertIn(f"bout {n:,} accounts followed", flat(SHORT[short]))
        self.assertEqual({s for s in recs if s not in FOLLOWERS}, {"h2-2026-russia-4", "h2-2025-russia-2", "h2-2025-iran"})

    def test_the_text_names_each_audience(self):
        recs = records()
        s = feed.summary(recs["h2-2026-iran-3"])
        self.assertIn("Counts: 23 Facebook accounts, 13 Pages, 1 Group, 11 Instagram accounts, about 12,800 followers of the "
                      "Pages, about 400 followers of the Group, about 4,200 followers of the Instagram accounts. The same people "
                      "can be in more than one of these audiences, so Undertow does not add them up.", s)
        s = feed.summary(recs["h2-2026-iran"])
        self.assertIn("31 Instagram accounts, about 79,400 followers of the Instagram accounts.", s)
        self.assertNotIn("audiences", s)

    def test_figures_after_the_first_paragraph_are_read(self):
        c = records()["h1-2026-pakistan"]["counts"]
        self.assertEqual({k: c[k] for k in ("facebook_accounts", "pages", "instagram_accounts")},
                         {"facebook_accounts": 23, "pages": 8, "instagram_accounts": 14})

    def test_figures_of_several_campaigns_stay_apart(self):
        recs = records()
        self.assertEqual(recs["h2-2026-russia-4"]["campaign_counts"], [
            {"facebook_accounts": 10, "pages": 7, "instagram_accounts": 4, "page_followers": 1300},
            {"facebook_accounts": 25, "pages": 13, "instagram_accounts": 13, "page_followers": 9600,
             "instagram_account_followers": 10400},
            {"facebook_accounts": 69, "pages": 58, "groups": 3, "instagram_accounts": 14, "page_followers": 8000,
             "instagram_account_followers": 900}])
        self.assertEqual(recs["h2-2025-russia-2"]["campaign_counts"], [
            {"facebook_accounts": 67, "pages": 70, "groups": 2, "page_followers": 621400, "group_followers": 4200},
            {"facebook_accounts": 10, "pages": 2, "instagram_accounts": 9, "page_followers": 20800,
             "instagram_account_followers": 3100}])
        for short, r in recs.items():
            several = short in ("h2-2026-russia-4", "h2-2025-russia-2")
            self.assertEqual("campaign_counts" in r, several, short)
            if several:
                self.assertEqual(set(r["counts"]), {"indicators"})      # no figure for the whole report
                self.assertIn(f"Meta gives figures for {len(r['campaign_counts'])} separate campaigns in this report, and "
                              "Undertow does not add them up. Campaign 1: ", feed.summary(r))
        p = feed.feature(recs["h2-2025-russia-2"], "2026-12-30T00:00:00Z")["properties"]
        self.assertEqual(len(p["operation"]["campaign_counts"]), 2)
        self.assertIn("Campaign 2: 10 Facebook accounts, 2 Pages, 9 Instagram accounts, about 20,800 followers of the Pages, "
                      "about 3,100 followers of the Instagram accounts.", p["summary"])

    def test_followers_in_a_paragraph_of_their_own_belong_to_the_removal_before(self):
        self.assertEqual(meta.removals(["We removed 5 Pages and 1 Group.", "About 1.5 million accounts followed one or more of "
                                        "these Pages, and about 20 people joined this Group.", "Nothing to read here."]),
                         [{"pages": 5, "groups": 1, "page_followers": 1500000, "group_followers": 20}])
        self.assertEqual(meta.removals(["The network ran 5 Pages."]), [])       # not stated as removed

    def test_an_origin_quote_ends_before_the_targets(self):
        got = {s: NETWORKS[n]["origin_wording"] for s, n in SHORT.items()}
        self.assertEqual({s for s, w in got.items() if w is None},
                         {"h2-2026-russia-4", "h2-2025-russia-2", "h2-2025-iran", "h1-2026-pakistan", "h1-2026-iran-2"})
        self.assertEqual((got["h2-2026-iran-2"], got["h1-2026-russia-2"], got["h1-2026-iran-1"], got["h2-2025-moldova"],
                          got["h2-2025-poland"], got["h2-2026-france-and-spain"]),
                         ("originating in Iran", "originating in Russia", "originated in Iran",
                          "originating in and targeting Moldova", "originating in and targeting Poland",
                          "originating in France and Spain"))


if __name__ == "__main__":
    unittest.main()
