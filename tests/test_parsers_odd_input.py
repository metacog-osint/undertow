"""Disclosure parsers fed empty, truncated or oddly shaped upstream replies.

    python -m unittest discover -s tests

Each parser must either read what is there or fail loudly. None may invent an entry, return an indicator value, or
let a reply that changed shape pass as a good read with nothing in it.
"""
from __future__ import annotations

import json
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "doctrine" / "kit" / "python"))

from undertow import eeas, google, meta, openai_rss, reporters, tiktok  # noqa: E402

README_ROWS = """# Threat research

| Period | Report | Origin | Targets |
|---|---|---|---|
| H2 2026 | [Russia network](indicators/meta-h2-2026-x.md) | Russia | Ukraine, Moldova |
| H2 2026 | [A PDF, not a network file](indicators/foo.pdf) | Russia | Ukraine |
|H1 2026|[No spaces](https://github.com/meta/threat-research/blob/main/indicators/meta-h1-2026-y.md)|Iran|Israel|
| H3 2026 | [No such half-year](indicators/z.md) | Iran | Israel |
| H1 2026 | Russia network without a link | Russia | Ukraine |
"""

NETWORK = """# A network

## Network Summary

This network originated in Russia and targeted Ukraine. We removed 12 Facebook accounts, 3 Pages and 2 Instagram \
accounts. About 1,200 accounts followed one or more of these Pages.

## Indicators of Compromise

| Indicator type | Indicator |
| :--- | :--- |
| Domain | `example-fixture[.]com` |
| Facebook account | `https://facebook.com/fixture.handle` |
| Domain | `example-fixture2[.]org` |

## Other section

| Not an indicator | `kept-out[.]net` |
"""

RSS_ODD = b"""<?xml version="1.0"?><rss><channel>
<item><title>A</title><pubDate>not a date</pubDate><link>https://openai.com/index/a/</link></item>
<item><title>B</title><link>https://openai.com/index/b/</link></item>
<item><title> C </title><description>d</description><pubDate>Tue, 10 Nov 2026 12:00:00 GMT</pubDate>
<link> https://openai.com/index/c/ </link></item>
</channel></rss>"""

ENTRY = ("We terminated 5 YouTube channels as part of our investigation into coordinated influence operations linked to "
         "Russia. The campaign was sharing content in Russian that was supportive of Russia.")


class Meta(unittest.TestCase):
    def test_readme_reads_only_well_formed_network_rows(self):
        self.assertEqual(meta.parse_readme(""), [])
        rows = meta.parse_readme(README_ROWS)
        self.assertEqual([r["file"] for r in rows], ["meta-h2-2026-x.md", "meta-h1-2026-y.md"])
        self.assertEqual(rows[0]["targets_text"], "Ukraine, Moldova")

    def test_empty_network_file_gives_zero_counts_not_an_error(self):
        net = meta.parse_network("")
        self.assertEqual((net["paragraphs"], net["indicator_count"], net["counts"], net["followers"]),
                         ([], 0, {}, None))

    def test_network_counts_indicators_and_returns_no_values(self):
        net = meta.parse_network(NETWORK)
        self.assertEqual(net["indicators_by_type"], {"domain": 2, "facebook_account": 1})
        self.assertEqual(net["indicator_count"], 3)     # the separator row and other sections are not counted
        self.assertEqual(net["counts"], {"facebook_accounts": 12, "pages": 3, "instagram_accounts": 2})
        self.assertEqual(net["followers"], 1200)
        blob = json.dumps(net)
        for value in ("example-fixture", "facebook.com/fixture", "fixture.handle", "kept-out"):
            self.assertNotIn(value, blob)

    def test_record_without_its_network_file_is_left_out_not_made_up(self):
        rows = meta.parse_readme(README_ROWS)
        recs = meta.build_records(rows, {"meta-h2-2026-x.md": meta.parse_network(NETWORK)}, {})
        self.assertEqual([r["key"] for r in recs], ["meta:meta-h2-2026-x"])
        self.assertIsNone(recs[0]["disclosed_at"])     # no commit date read: the period only, no invented date
        self.assertEqual(recs[0]["counts"]["indicators"], 3)

    def test_commit_dates_skip_odd_commits_and_keep_the_oldest(self):
        body = json.dumps([
            {"commit": {"message": "Add threat indicators: a.md", "committer": {"date": "2026-08-02T00:00:00Z"}}},
            {"commit": {"message": "Add threat indicators: a.md", "committer": {"date": "2026-08-01T00:00:00Z"}}},
            {"commit": None}, {},
            {"commit": {"message": "Fix a typo", "committer": {"date": "2026-08-03T00:00:00Z"}}},
            {"commit": {"message": "Add threat indicators: b.md"}},
        ]).encode()
        self.assertEqual(meta.parse_commit_dates(body), {"a.md": "2026-08-01T00:00:00Z"})
        self.assertEqual(meta.parse_commit_dates(b"[]"), {})

    def test_commit_api_error_reply_raises(self):
        # GitHub answers a rate limit with an object, not a list; the lane notes it and goes on without dates.
        with self.assertRaises(Exception):
            meta.parse_commit_dates(b'{"message": "API rate limit exceeded"}')
        with self.assertRaises(ValueError):
            meta.parse_commit_dates(b"<html>")


class Feeds(unittest.TestCase):
    """OpenAI's RSS and the reporters' WordPress feeds share a shape."""

    def test_items_with_no_readable_date_are_skipped_the_rest_kept(self):
        for parse in (openai_rss.parse_rss, reporters.parse_page):
            items = parse(RSS_ODD)
            self.assertEqual([(i["title"], i["link"], i["published"]) for i in items],
                             [("C", "https://openai.com/index/c/", "2026-11-10T12:00:00Z")], parse.__module__)

    def test_empty_channel_is_no_items(self):
        for parse in (openai_rss.parse_rss, reporters.parse_page):
            self.assertEqual(parse(b"<rss><channel></channel></rss>"), [])

    def test_html_error_page_or_empty_reply_raises(self):
        for parse in (openai_rss.parse_rss, reporters.parse_page):
            for body in (b"", b"<html><body>Service Unavailable", b"<?xml version='1.0'?><rss><channel><item>"):
                with self.assertRaises(ET.ParseError, msg=f"{parse.__module__}: {body[:20]!r}"):
                    parse(body)

    def test_truncated_recorded_feed_raises(self):
        body = (FIX / "openai_rss.xml").read_bytes()
        with self.assertRaises(ET.ParseError):
            openai_rss.parse_rss(body[: len(body) // 2])

    def test_reporter_read_fails_loudly_when_the_first_page_holds_nothing(self):
        rep = reporters.REPORTERS["dfrlab"]
        with self.assertRaises(ValueError):
            reporters.read(rep, lambda n: b"<rss><channel></channel></rss>", None, pause=0)
        with self.assertRaises(ValueError):
            reporters.read(rep, lambda n: None, None, pause=0)

    def test_reporter_item_outside_its_own_site_or_before_since_is_not_kept(self):
        rep = reporters.REPORTERS["checkfirst"]
        base = {"title": "Storm-1516 again", "description": "", "categories": [], "published": "2026-10-01T10:00:00Z",
                "link": "https://checkfirst.network/storm-1516-again/"}
        self.assertIsNotNone(reporters.build_record(rep, base))
        self.assertIsNone(reporters.build_record(rep, dict(base, published="2023-12-31T23:59:59Z")))
        self.assertIsNone(reporters.build_record(rep, dict(base, link="https://checkfirst.network.example/x/")))


class Google(unittest.TestCase):
    def test_empty_page_has_no_entries_and_no_date(self):
        self.assertEqual(google.parse_page(b"", 2026, 3),
                         {"year": 2026, "quarter": 3, "published": None, "modified": None, "updated": None,
                          "entries": [], "unparsed": []})

    def test_unreadable_date_is_none_and_odd_entries_are_counted_as_unparsed(self):
        body = ("<article><p>Last updated on Febtober 31, 2026</p><p>" + ENTRY + "</p><h3>July</h3><p>" + ENTRY
                + "</p><p>We did something odd with 3 YouTube channels.</p><p>We terminated 2 Blogger blogs as part of "
                "our investigation into coordinated influence operations.</p></article>").encode()
        pg = google.parse_page(body, 2026, 3)
        self.assertIsNone(pg["updated"])
        self.assertEqual([(e["key"], e["origin"], e["assets"]) for e in pg["entries"]],
                         [("google:2026-q3:2026-07:01", ["RU"], {"youtube_channels": 5}),
                          ("google:2026-q3:2026-07:03", [], {"blogger_blogs": 2})])
        self.assertEqual(pg["unparsed"], [{"key": "google:2026-q3:2026-07:02", "month": "2026-07",
                                           "assets": {"youtube_channels": 3}}])
        recs = google.build_records([pg], {(2026, 3): google.PAGE_URL.format(q=3, y=2026)})
        self.assertEqual(len(recs), len(pg["entries"]))
        self.assertTrue(all(r["disclosed_at"] is None and r["disclosed_precision"] is None for r in recs))

    def test_month_headings_in_a_new_form_leave_nothing_parsed(self):
        # Entries are read only under a bare month heading. If Google changes the heading, the page reads as
        # empty, and the lane refuses an empty page (tools/undertow.py _lane_google).
        body = ("<article><h3>July 2026</h3><p>" + ENTRY + "</p></article>").encode()
        pg = google.parse_page(body, 2026, 3)
        self.assertEqual((pg["entries"], pg["unparsed"]), ([], []))

    def test_recorded_pages_keys_unique(self):
        for name, (y, q) in (("google_q2_2026.html", (2026, 2)), ("google_q3_2026.html", (2026, 3))):
            pg = google.parse_page((FIX / name).read_bytes(), y, q)
            keys = [e["key"] for e in pg["entries"]] + [u["key"] for u in pg["unparsed"]]
            self.assertTrue(keys, name)
            self.assertEqual(len(keys), len(set(keys)), name)


class TikTok(unittest.TestCase):
    def test_reply_that_is_not_a_report_is_refused(self):
        for body in (b"", b"not json", b"[]", b"null", b'{"chapters": []}', b'{"id": 9}', b"<html></html>"):
            self.assertIsNone(tiktok.is_report(body), body)

    def test_report_with_no_chapters_has_no_entries(self):
        rep = tiktok.parse_report({"id": 9})
        self.assertEqual((rep["entries"], rep["window"]), ([], None))
        self.assertEqual(tiktok.build_records([rep]), [])

    def test_the_same_network_text_twice_is_one_entry(self):
        s = ("Hungary - 107 Accounts; 37,070 Followers. We assess that this network operated from Hungary and "
             "targeted a Hungarian audience. More text follows here.")
        rep = tiktok.parse_report({"id": 9, "chapters": [{"a": s}, {"b": [s, {"c": s}]}]})
        self.assertEqual(len(rep["entries"]), 1)
        e = rep["entries"][0]
        self.assertEqual((e["origin"], e["accounts"], e["followers"]), (["HU"], 107, 37070))

    def test_recorded_reports_give_unique_keys(self):
        reports = [tiktok.parse_report(json.loads((FIX / f"tiktok_report_{n}.json").read_text(encoding="utf-8")))
                   for n in (5, 6, 8, 9)]
        recs = tiktok.build_records(reports)
        self.assertEqual(len(recs), sum(len(r["entries"]) for r in reports))
        self.assertEqual(len({r["key"] for r in recs}), len(recs))


class EEAS(unittest.TestCase):
    def test_page_checks(self):
        reg = eeas.load_registers()[-1]
        self.assertEqual(eeas.check_page(b"", reg), {"listed": False, "newer_report": None})
        self.assertEqual(eeas.check_page(b"\xff\xfe garbage", reg)["listed"], False)
        self.assertTrue(eeas.check_page(reg["report"]["landing_url"].encode(), reg)["listed"])
        self.assertEqual(eeas.check_page(b"<a>The 5th EEAS Report on FIMI Threats</a>", reg)["newer_report"], 5)

    def test_register_rows_each_give_one_record(self):
        for reg in eeas.load_registers():
            recs = eeas.build_records(reg)
            self.assertEqual(len(recs), len(reg["operations"]))
            self.assertEqual(len({r["key"] for r in recs}), len(recs))


if __name__ == "__main__":
    unittest.main()
