"""What the page's own helpers print (site_src/app.js), run in Node: a date known only to the month as the month, and a
count of one in the singular. The feed's text follows the same rule for counts."""
import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "doctrine" / "kit" / "python")]
from undertow import feed  # noqa: E402

APP = (ROOT / "site_src" / "app.js").read_text(encoding="utf-8")


def function(name: str) -> str:
    """One helper of the page, as written: a one-line function, or everything up to the brace that closes it."""
    m = re.search(rf"^  function {name}\([^\n]*\}}$|^  function {name}\(.*?^  \}}$", APP, re.S | re.M)
    if not m:
        raise AssertionError(f"app.js has no function {name}")
    return m.group(0)


@unittest.skipUnless(shutil.which("node"), "Node is not installed")
class PageText(unittest.TestCase):
    def run_js(self, names, expressions, setup=""):
        code = "\n".join([setup, *(function(n) for n in names)]) + "\nconsole.log(JSON.stringify([" + ", ".join(expressions) + "]));"
        r = subprocess.run(["node", "-"], input=code, capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_a_month_only_date_is_printed_as_the_month(self):
        got = self.run_js(["day", "known", "dmy"], [
            'known("2026-06-01T00:00:00Z", "month")', 'known("2026-06-01T00:00:00Z", "day")', 'known("2026-06-01", "month")',
            'known("2024-08-16T11:00:00Z", null)', 'dmy("2026-06-01T00:00:00Z", "month")', 'dmy("2026-06-01T00:00:00Z", "day")'])
        self.assertEqual(got, ["2026-06", "2026-06-01", "2026-06", "2024-08-16", "June 2026", "1 Jun 2026"])

    def test_the_page_prints_no_disclosure_date_without_its_precision(self):
        """Every place that prints an item's date passes its precision on. itemDate only sorts and gives the month."""
        printed = [ln.strip() for ln in APP.splitlines() if re.search(r"\b(day|dmy|stamp|known)\((it|take)\.disclosed_at", ln)
                   and not ln.strip().startswith("return day(it.disclosed_at) ||")]
        self.assertEqual(len(printed), 3)
        for ln in printed:
            for call in re.findall(r"\b(?:dmy|stamp|known)\((?:it|take)\.disclosed_at[^)]*\)", ln):
                self.assertIn("disclosed_precision", call)

    def test_a_count_of_one_is_singular_on_the_page(self):
        got = self.run_js(["num", "counts"], [
            'counts({ news_discover_domains: 1, youtube_channels: 158 })', 'counts({ ads_accounts: 1, blogger_blogs: 1 })',
            'counts({ claude_accounts: 1, false_narratives: 1 })', 'counts({ facebook_pages: 1, groups: 1, additional_domains: 1 })',
            'counts({ indicators: 1, followers: 1200, operations: 2 })'])
        self.assertEqual(got, ["1 domain blocked from News and Discover, 158 YouTube channels", "1 Ads account, 1 Blogger blog",
                               "1 Claude account banned, 1 false narrative", "1 Page, 1 Group, 1 additional domain",
                               "1 indicator (count only), 1,200 followers, 2 operations"])

    def test_followers_are_printed_per_audience_and_campaigns_apart(self):
        """The page and the feed's text print the same words for the same figures."""
        c = {"pages": 13, "groups": 1, "instagram_accounts": 11, "page_followers": 12800, "group_followers": 400,
             "instagram_account_followers": 4200}
        want = ("13 Pages, 1 Group, 11 Instagram accounts, about 12,800 followers of the Pages, about 400 followers of the "
                "Group, about 4,200 followers of the Instagram accounts")
        item = {"publisher": "meta", "campaign_counts": [{"pages": 2, "page_followers": 1300}, {"facebook_accounts": 1}]}
        got = self.run_js(["num", "counts", "campaigns"], [f"counts({json.dumps(c)})", f"campaigns({json.dumps(item)})",
                                                           'campaigns({ publisher: "google" })'],
                          setup='var PUB = { meta: "Meta" }; function esc(s) { return String(s); }')
        self.assertEqual((got[0], feed._counts_text(c)), (want, want))
        self.assertIn("Meta gives figures for 2 separate campaigns in this report. They are not added up.", got[1])
        self.assertTrue(got[1].endswith("<br>Campaign 1: 2 Pages, about 1,300 followers of the Pages<br>Campaign 2: 1 Facebook "
                                        "account"), got[1])
        self.assertEqual(got[2], "")


class FeedText(unittest.TestCase):
    def test_a_count_of_one_is_singular_in_the_feed(self):
        for counts, want in (({"news_discover_domains": 1}, "1 domain blocked from Google News and Discover"),
                             ({"domains": 1, "youtube_channels": 4167}, "1 domain, 4,167 YouTube channels"),
                             ({"ads_accounts": 1, "adsense_accounts": 2}, "1 Ads account, 2 AdSense accounts"),
                             ({"claude_accounts": 1, "groups": 1, "pages": 2}, "1 Claude account banned, 1 Group, 2 Pages"),
                             ({"facebook_accounts": 0, "operations": 2}, "2 operations")):
            self.assertEqual(feed._counts_text(counts), want)


if __name__ == "__main__":
    unittest.main()
