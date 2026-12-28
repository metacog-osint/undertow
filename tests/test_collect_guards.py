"""collect when an upstream reply breaks: the lane fails loudly, keeps its last good copy, and the snapshot it saves
holds every record it reports.

    python -m unittest discover -s tests

Each case starts from one good collect of the recorded replies (tests/fixtures), then changes one reply.
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
import urllib.error
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "doctrine" / "kit" / "python"))

import importlib.util  # noqa: E402

_spec = importlib.util.spec_from_file_location("undertow_cli_guards", ROOT / "tools" / "undertow.py")
cli = importlib.util.module_from_spec(_spec)   # tools/undertow.py (its name clashes with the package)
_spec.loader.exec_module(cli)

from undertow import eeas, meta, openai_rss, reporters  # noqa: E402

MANIFEST = json.loads((FIX / "MANIFEST.json").read_text(encoding="utf-8"))
BY_URL = {v["url"]: FIX / name for name, v in MANIFEST["files"].items()}
HTML_ERROR = b"<html><head><title>502 Bad Gateway</title></head><body>Bad Gateway</body></html>"


def recorded(url: str, timeout: int = 60) -> bytes:
    if url in BY_URL:
        return BY_URL[url].read_bytes()
    raise urllib.error.HTTPError(url, 404, "not recorded", {}, None)


def replacing(match, body=None, code=None):
    """A getter that answers URLs containing `match` with `body`, or with HTTP `code`."""
    def get(url, timeout=60):
        if match(url):
            if code is not None:
                raise urllib.error.HTTPError(url, code, "test", {}, None)
            return body
        return recorded(url, timeout)
    return get


def short_openai_rss() -> bytes:
    """The recorded OpenAI feed cut to its first three items, still well-formed."""
    root = ET.fromstring((FIX / "openai_rss.xml").read_bytes())
    ch = root.find("channel")
    for it in ch.findall("item")[3:]:
        ch.remove(it)
    return ET.tostring(root)


CASES = {
    # lane: (getter, what the error must say)
    "meta": (replacing(lambda u: u == meta.README_URL, b"# Threat research\n\nNo table today.\n"), "README table"),
    "openai": (replacing(lambda u: u == openai_rss.RSS_URL, short_openai_rss()), "RSS parsed to 3 items"),
    "google": (replacing(lambda u: "influence-operations-bulletin-q" in u,
                         b"<article><h3>July 2026</h3><p>Nothing here.</p></article>"), "parsed to no entries"),
    "tiktok": (replacing(lambda u: "disinfocode.eu/reports/tiktok/" in u, HTML_ERROR), "no TikTok report"),
    "eeas": (replacing(lambda u: u == eeas.FIMI_PAGE, code=503), "503"),
    "dfrlab": (replacing(lambda u: u.startswith(reporters.REPORTERS["dfrlab"].feed_url), HTML_ERROR),
               "feed parsed to no items"),
    "checkfirst": (replacing(lambda u: u.startswith(reporters.REPORTERS["checkfirst"].feed_url),
                             (FIX / "checkfirst_feed_01.xml").read_bytes()[:2000]), "ParseError"),
}


class GuardBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.good_root = Path(tempfile.mkdtemp(prefix="undertow-guard-"))
        cls.returned = cli.collect(root=cls.good_root, getter=recorded)
        cls.good_text = (cls.good_root / "data" / "snapshot.json").read_text(encoding="utf-8")
        cls.good = json.loads(cls.good_text)    # as saved (JSON gives lists where the lanes build tuples)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.good_root, ignore_errors=True)

    def fresh(self, with_previous=True) -> Path:
        root = Path(tempfile.mkdtemp(prefix="undertow-guard-run-"))
        self.addCleanup(shutil.rmtree, root, True)
        if with_previous:
            (root / "data").mkdir()
            (root / "data" / "snapshot.json").write_text(self.good_text, encoding="utf-8")
        return root


class BrokenReplyKeepsLastGoodCopy(GuardBase):
    def test_baseline_run_reads_every_lane(self):
        self.assertEqual({lane: st["status"] for lane, st in self.good["lanes"].items()},
                         {lane: "ok" for lane in cli.LANES})

    def test_each_broken_reply_fails_its_lane_only(self):
        for lane, (get, said) in CASES.items():
            with self.subTest(lane=lane):
                root = self.fresh()
                snap = cli.collect(root=root, getter=get)
                st = snap["lanes"][lane]
                self.assertEqual(st["status"], "failed")
                self.assertIn(said, st["error"])
                self.assertTrue(st["from_previous"])
                self.assertEqual(st["failures"], 1)
                self.assertEqual(st["fetched_at"], self.good["lanes"][lane]["fetched_at"])
                # The last good copy, row for row: nothing dropped, nothing new.
                self.assertEqual(snap["records"][lane], self.good["records"][lane])
                self.assertEqual(st["items"], len(self.good["records"][lane]))
                for other in cli.LANES:
                    if other != lane:
                        self.assertEqual(snap["lanes"][other]["status"], "ok", f"{lane} broke {other}")

    def test_failures_count_up_and_a_good_read_resets_them(self):
        get = CASES["meta"][0]
        root = self.fresh()
        cli.collect(root=root, getter=get)
        snap = cli.collect(root=root, getter=get)
        st = snap["lanes"]["meta"]
        self.assertEqual((st["status"], st["failures"], st["items"]), ("failed", 2, len(self.good["records"]["meta"])))
        self.assertEqual(snap["records"]["meta"], self.good["records"]["meta"])
        snap = cli.collect(root=root, getter=recorded)
        self.assertEqual((snap["lanes"]["meta"]["status"], snap["lanes"]["meta"]["failures"]), ("ok", 0))

    def test_failed_first_run_is_empty_never_made_up(self):
        root = self.fresh(with_previous=False)
        snap = cli.collect(root=root, getter=CASES["meta"][0])
        st = snap["lanes"]["meta"]
        self.assertEqual((st["status"], st["from_previous"], st["items"], st["fetched_at"]), ("failed", False, 0, None))
        self.assertEqual(snap["records"]["meta"], [])
        self.assertEqual(snap["extra"]["meta"], {})

    def test_every_lane_down_saves_the_last_copy_whole(self):
        def down(url, timeout=60):
            raise urllib.error.HTTPError(url, 503, "down", {}, None)
        root = self.fresh()
        snap = cli.collect(root=root, getter=down)
        for lane in cli.LANES:
            if lane in ("watch", "anthropic"):
                continue        # read from a committed register, not fetched
            self.assertEqual(snap["lanes"][lane]["status"], "failed", lane)
            self.assertEqual(snap["records"][lane], self.good["records"][lane], lane)

    def test_meta_commit_dates_failing_keeps_the_lane(self):
        root = self.fresh()
        snap = cli.collect(root=root, getter=replacing(lambda u: u == meta.COMMITS_URL, b'{"message": "rate limit"}'))
        self.assertEqual(snap["lanes"]["meta"]["status"], "ok")
        self.assertIn("commit dates not read", snap["extra"]["meta"]["note"])
        self.assertEqual(len(snap["records"]["meta"]), len(self.good["records"]["meta"]))
        self.assertTrue(all(r["disclosed_at"] is None for r in snap["records"]["meta"]))


class OnlyAndSave(GuardBase):
    def test_only_keeps_the_other_lanes_exactly(self):
        root = self.fresh()
        snap = cli.collect(root=root, getter=recorded, only=["openai"])
        self.assertEqual(snap["lanes"]["openai"]["status"], "ok")
        for lane in cli.LANES:
            if lane == "openai":
                continue
            self.assertEqual(snap["records"][lane], self.good["records"][lane], lane)
            self.assertEqual(snap["extra"][lane], self.good["extra"][lane], lane)
            self.assertTrue(snap["lanes"][lane]["from_previous"], lane)

    def test_only_with_no_previous_marks_lanes_not_run(self):
        root = self.fresh(with_previous=False)
        snap = cli.collect(root=root, getter=recorded, only=["eeas"])
        self.assertEqual(snap["lanes"]["eeas"]["status"], "ok")
        self.assertEqual({snap["lanes"][lane]["status"] for lane in cli.LANES if lane != "eeas"}, {"not run"})
        self.assertEqual({len(snap["records"][lane]) for lane in cli.LANES if lane != "eeas"}, {0})

    def test_saved_snapshot_holds_every_record_reported(self):
        saved = self.good
        self.assertEqual(saved, json.loads(json.dumps(self.returned)))
        for lane, st in saved["lanes"].items():
            self.assertEqual(st["items"], len(saved["records"][lane]), lane)
        for lane in cli.LANES:
            keys = [r.get("key") or r.get("id") for r in saved["records"][lane]]
            self.assertNotIn(None, keys, lane)
            self.assertEqual(len(keys), len(set(keys)), f"{lane}: duplicate record keys")

    def test_saved_snapshot_is_strict_json(self):
        def refuse(c):
            raise ValueError(f"non-finite number {c} in data/snapshot.json")
        json.loads(self.good_text, parse_constant=refuse)

    def test_build_refuses_with_no_snapshot(self):
        root = self.fresh(with_previous=False)
        with self.assertRaises(SystemExit):
            cli.build_site(root=root)
        self.assertFalse((root / "site").exists())


if __name__ == "__main__":
    unittest.main()
