"""The site build: every file the page needs is written, the data files are strict JSON in the shape the page
reads, and every collected record becomes exactly one feed item and one page row.

    python -m unittest discover -s tests

Runs collect on the recorded replies (tests/fixtures) and build in a scratch root that holds a copy of site_src/
and doctrine/*.md, as the repository does.
"""
from __future__ import annotations

import json
import math
import re
import shutil
import sys
import tempfile
import unittest
import urllib.error
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "doctrine" / "kit" / "python"))

import importlib.util  # noqa: E402

_spec = importlib.util.spec_from_file_location("undertow_cli_site", ROOT / "tools" / "undertow.py")
cli = importlib.util.module_from_spec(_spec)   # tools/undertow.py (its name clashes with the package)
_spec.loader.exec_module(cli)

MANIFEST = json.loads((FIX / "MANIFEST.json").read_text(encoding="utf-8"))
BY_URL = {v["url"]: FIX / name for name, v in MANIFEST["files"].items()}
DATA_FILES = ["data/feed.geojson", "data/stix.json", "data/events.json", "data/snapshot.json", "data/baseline.json"]
# What site_src/app.js reads from data/snapshot.json.
PAGE_KEYS = {"generated_at", "method_version", "disarm_version", "disarm_rules_status", "finding", "review", "lanes",
             "extra", "items", "events", "country_names", "rules", "operations"}


def recorded(url: str, timeout: int = 60) -> bytes:
    if url in BY_URL:
        return BY_URL[url].read_bytes()
    raise urllib.error.HTTPError(url, 404, "not recorded", {}, None)


def refuse(c):
    raise ValueError(f"non-finite number {c}")


def stamp(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


class SiteBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="undertow-site-"))
        shutil.copytree(ROOT / "site_src", cls.tmp / "site_src")
        (cls.tmp / "doctrine").mkdir()
        for p in (ROOT / "doctrine").glob("*.md"):
            shutil.copy(p, cls.tmp / "doctrine" / p.name)
        cls.snap = cli.collect(root=cls.tmp, getter=recorded)
        cls.files = cli.build_site(root=cls.tmp)
        cls.site = cls.tmp / "site"
        cls.data = {rel: json.loads((cls.site / rel).read_text(encoding="utf-8"), parse_constant=refuse)
                    for rel in DATA_FILES}
        cls.records = cli.all_records(json.loads((cls.tmp / "data" / "snapshot.json").read_text(encoding="utf-8")))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_every_returned_file_is_on_disk_as_returned(self):
        for rel, txt in self.files.items():
            got = (self.site / rel).read_bytes() if isinstance(txt, bytes) else (self.site / rel).read_text(encoding="utf-8")
            self.assertEqual(got, txt, rel)
        on_disk = {p.relative_to(self.site).as_posix() for p in self.site.rglob("*") if p.is_file()}
        self.assertEqual(on_disk, set(self.files))

    def test_site_src_and_doctrine_copied_byte_for_byte(self):
        for p in (ROOT / "site_src").rglob("*"):
            if p.is_file():
                rel = p.relative_to(ROOT / "site_src").as_posix()
                self.assertEqual((self.site / rel).read_bytes(), p.read_bytes(), rel)
        for p in (ROOT / "doctrine").glob("*.md"):
            self.assertEqual((self.site / "doctrine" / p.name).read_bytes(), p.read_bytes(), p.name)
        self.assertTrue((self.site / "index.html").is_file() and (self.site / "404.html").is_file())

    def test_local_links_in_the_pages_resolve(self):
        for page in ("index.html", "404.html"):
            html = (self.site / page).read_text(encoding="utf-8")
            for ref in re.findall(r'(?:src|href)="([^"]+)"', html):
                if ref.startswith(("http:", "https:", "data:", "#", "mailto:")) or ref == "/":
                    continue
                path = ref.split("#", 1)[0].split("?", 1)[0].lstrip("/")
                self.assertTrue((self.site / path).is_file(), f"{page}: {ref} is not built")
        for ref in re.findall(r'fetch\("([^"]+)"\)', (self.site / "app.js").read_text(encoding="utf-8")):
            self.assertTrue((self.site / ref).is_file(), f"app.js fetches {ref}, which is not built")

    def test_data_files_end_with_a_newline_and_hold_no_nan(self):
        for rel in DATA_FILES:
            txt = (self.site / rel).read_text(encoding="utf-8")
            self.assertTrue(txt.endswith("\n"), rel)
            self.assertNotRegex(txt, r"\b(NaN|-?Infinity)\b", rel)

    def test_one_feed_item_per_record_plus_enforcement_items(self):
        feats = self.data["data/feed.geojson"]["features"]
        ids = [f["properties"]["id"] for f in feats]
        self.assertEqual(len(ids), len(set(ids)), "duplicate feed item ids")
        keys = [r["key"] for r in self.records]
        self.assertEqual(len(keys), len(set(keys)), "duplicate record keys")
        record_ids = {cli.feed.item_id(k) for k in keys}
        self.assertLessEqual(record_ids, set(ids))
        extra = [i for i in ids if i not in record_ids]
        self.assertTrue(all(i.startswith("UT-ENFORCEMENT-") for i in extra), extra[:5])
        self.assertEqual(len(feats), len(self.records) + len(extra))

    def test_one_page_row_per_record_and_the_keys_the_page_reads(self):
        page = self.data["data/snapshot.json"]
        self.assertLessEqual(PAGE_KEYS, set(page))
        rows = page["items"]
        self.assertEqual(len(rows), len(self.records))
        self.assertEqual({r["id"] for r in rows}, {cli.feed.item_id(r["key"]) for r in self.records})
        self.assertEqual(set(page["lanes"]), set(cli.LANES))
        self.assertIsNone(page["finding"])      # the recorded pages lack Google's first quarter of 2026
        marks = [f["properties"]["human_review"] for f in self.data["data/feed.geojson"]["features"]]
        by_machine = {r["publisher"] for r in self.records if (r.get("register") or {}).get("reviewed_by") == "machine-read"}
        self.assertEqual(page["review"], {"read": len(marks) - marks.count("none"), "total": len(marks),
                                          "machine_read_twice": sorted(by_machine)})
        ccs = {c for r in rows for c in r["origin"] + r["targets"] + r["countries_named"] + r["alignment"]}
        self.assertLessEqual(ccs, set(page["country_names"]))

    def test_the_page_prints_a_reporter_s_name_and_never_its_key(self):
        """A watch register reporter is known to the feed by a key such as "watch:iftas". Every entry's details, opened on
        the page, print its name where they say who else names the operation, and no part of the page prints a key."""
        import page_render
        rows = self.data["data/snapshot.json"]["items"]
        names = {r["independence_group"]: r["reporter"]["name"] for r in self.records if r["publisher"] == "watch"}
        named = [(r["key"], g) for r in self.records for g in r.get("corroborated_by") or [] if g.startswith("watch:")]
        self.assertTrue(named)
        by_id = {r["id"]: r for r in rows}
        for key, g in named:
            self.assertIn(names[g], by_id[cli.feed.item_id(key)]["corroborated_by"])
        if not page_render.NODE:
            self.skipTest("Node is not installed")
        drawn = page_render.draw(self.data["data/snapshot.json"], self.data["data/baseline.json"])
        self.assertLessEqual({r["id"] for r in rows}, set(drawn))
        for where, html in drawn.items():
            self.assertNotIn("watch:", html, where)
        said = [r for r in rows if r["confidence"] and "G7 Rapid Response Mechanism (Global Affairs Canada)" in r["corroborated_by"]]
        self.assertTrue(said)
        for r in said:
            self.assertRegex(drawn[r["id"]], r"\(also named by [^)]*G7 Rapid Response Mechanism \(Global Affairs Canada\)")

    def test_every_publisher_with_rows_has_a_label_on_the_page(self):
        app = (self.site / "app.js").read_text(encoding="utf-8")
        labels = set(re.findall(r"(\w+): \"", re.search(r"var PUB = \{(.*?)\};", app, re.S).group(1)))
        pubs = {r["publisher"] for r in self.data["data/snapshot.json"]["items"]}
        self.assertLessEqual(pubs, labels)

    def test_item_times_and_places_are_sane(self):
        generated = stamp(self.data["data/feed.geojson"]["generated_at"])
        for f in self.data["data/feed.geojson"]["features"]:
            p = f["properties"]
            for k in ("data_as_of", "published_at", "event_start", "event_end"):
                if p.get(k):
                    stamp(p[k])
            self.assertLessEqual(stamp(p["published_at"]), generated, p["id"])
            self.assertTrue(p["title"].strip() and p["summary"].strip(), p["id"])
            g = f["geometry"]
            if g is None:
                continue
            pts = [g["coordinates"]] if g["type"] == "Point" else g["coordinates"]
            self.assertIn(g["type"], ("Point", "MultiPoint"), p["id"])
            for lon, lat in pts:
                self.assertTrue(math.isfinite(lon) and math.isfinite(lat), p["id"])
                self.assertTrue(-180 <= lon <= 180 and -90 <= lat <= 90, f"{p['id']}: {lon}, {lat}")

    def test_counts_are_whole_and_not_negative(self):
        for r in self.data["data/snapshot.json"]["items"]:
            for k, v in (r.get("counts") or {}).items():
                self.assertIsInstance(v, int, f"{r['id']}: {k}")
                self.assertGreaterEqual(v, 0, f"{r['id']}: {k}")

    def test_events_dates_parse(self):
        for e in self.data["data/events.json"]["events"]:
            datetime.strptime(e["date"], "%Y-%m-%d")

    def test_stix_ids_unique(self):
        ids = [o["id"] for o in self.data["data/stix.json"]["objects"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_check_passes_on_the_recorded_build(self):
        """`check` as update.yml runs it after the build (registers, feed linter, STIX, leak scan, watch register,
        listings), on the site built from the recorded replies: a pull request that would fail that step on this
        data fails its own check first."""
        root = Path(tempfile.mkdtemp(prefix="undertow-site-check-"))
        self.addCleanup(shutil.rmtree, root, True)
        shutil.copytree(ROOT / "doctrine", root / "doctrine", ignore=shutil.ignore_patterns("kit"))
        shutil.copytree(ROOT / "config", root / "config")
        shutil.copytree(self.site, root / "site")
        self.assertEqual(cli.check_all(root), [])

    def test_check_reports_a_feed_item_the_linter_refuses(self):
        root = Path(tempfile.mkdtemp(prefix="undertow-site-check-bad-"))
        self.addCleanup(shutil.rmtree, root, True)
        shutil.copytree(ROOT / "doctrine", root / "doctrine", ignore=shutil.ignore_patterns("kit"))
        shutil.copytree(ROOT / "config", root / "config")
        shutil.copytree(self.site, root / "site")
        feed_path = root / "site" / "data" / "feed.geojson"
        doc = json.loads(feed_path.read_text(encoding="utf-8"))
        feat = next(f for f in doc["features"] if f["properties"].get("actors"))
        feat["properties"]["actors"][0]["country"] = "Russia"        # a printed name where a code belongs
        feed_path.write_text(json.dumps(doc), encoding="utf-8")
        errs = cli.check_all(root)
        self.assertTrue(any(feat["properties"]["id"] in e and "country" in e for e in errs), errs[:3])

    def test_check_fails_when_there_is_no_build(self):
        empty = Path(tempfile.mkdtemp(prefix="undertow-site-empty-"))
        self.addCleanup(shutil.rmtree, empty, True)
        shutil.copytree(ROOT / "doctrine", empty / "doctrine", ignore=shutil.ignore_patterns("kit"))
        errs = cli.check_all(empty)
        self.assertTrue(any("feed.geojson is missing" in e for e in errs), errs[:3])


if __name__ == "__main__":
    unittest.main()
