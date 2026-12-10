"""Subscribable feeds: the build writes Atom and JSON Feed files under site/feeds/ with the kit's builder, from the
same items as data/feed.geojson (collected from the recorded replies in tests/fixtures), check_all validates them,
and the home page links them."""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "doctrine" / "kit" / "python"))

from test_site_build import cli, recorded  # noqa: E402
from tic_doctrine import feeds  # noqa: E402


class Feeds(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = Path(tempfile.mkdtemp(prefix="undertow-feeds-"))
        try:
            shutil.copytree(ROOT / "site_src", tmp / "site_src")
            (tmp / "doctrine").mkdir()
            for p in (ROOT / "doctrine").glob("*.md"):
                shutil.copy(p, tmp / "doctrine" / p.name)
            cli.collect(root=tmp, getter=recorded)
            cls.files = cli.build_site(root=tmp)
            out = tmp / "site" / "feeds"
            cls.problems = feeds.check_dir(out)
            cls.index = json.loads((out / "index.json").read_text(encoding="utf-8"))
            cls.items = json.loads((tmp / "site" / "data" / "feed.geojson").read_text(encoding="utf-8"))["features"]
            cls.main = (out / "feed.xml").read_text(encoding="utf-8")
            cls.leaks = cli.leak_scan(sorted(p for p in out.rglob("*") if p.suffix in (".xml", ".json")))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_every_file_is_valid_listed_and_returned(self):
        self.assertEqual(self.problems, [])
        paths = {f["path"] for f in self.index["feeds"]}
        self.assertIn("feeds/feed.xml", paths)
        self.assertIn("feeds/feed.json", paths)
        for source in cli.FEED_SOURCES:      # written even with no item from that publisher
            self.assertIn(f"feeds/source/{source}.xml", paths)
        self.assertLessEqual(paths | {"feeds/index.json"}, set(self.files))

    def test_the_feeds_carry_the_items(self):
        n = {f["path"]: f["entries"] for f in self.index["feeds"]}
        self.assertTrue(self.items)
        self.assertEqual(n["feeds/feed.xml"], min(len(self.items), feeds.LIMIT))
        google = [f for f in self.items if f["properties"]["sources"][0]["id"] == "google-iob"]
        self.assertEqual(n["feeds/source/google-iob.xml"], min(len(google), feeds.LIMIT))
        self.assertIn("https://undertow.theintelligence.company/feeds/feed.xml", self.main)
        self.assertNotIn("feed_source", json.dumps(self.items))      # the published feed is unchanged

    def test_the_feeds_pass_the_leak_scan(self):
        self.assertEqual(self.leaks, [])

    def test_every_item_publisher_has_a_known_feed(self):
        self.assertLessEqual({f["properties"]["sources"][0]["id"] for f in self.items}, set(cli.FEED_SOURCES))

    def test_the_home_page_links_the_feeds(self):
        page = (ROOT / "site_src" / "index.html").read_text(encoding="utf-8")
        self.assertIn('type="application/atom+xml" title="Undertow: new items and changes" href="feeds/feed.xml"', page)
        self.assertIn('<p class="subscribe">Subscribe:', page)
        for href in ("feeds/feed.xml", "feeds/feed.json", "feeds/source/google-iob.xml", "feeds/index.json"):
            self.assertIn(f'href="{href}"', page)


if __name__ == "__main__":
    unittest.main()
