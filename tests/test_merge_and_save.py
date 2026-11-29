"""Dedup, merge and save paths: the reporter lanes' merge, the append-only report archive, and the raw-copy store.

    python -m unittest discover -s tests

Counts in must equal counts out: a merge keeps one record per key and drops only what its rule drops, an archive
append writes exactly the lines it reports, and a fetch stores the bytes it hashed.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "doctrine" / "kit" / "python"))

from undertow import archive, fetch, reporters  # noqa: E402
from tic_doctrine import history  # noqa: E402

REP = reporters.REPORTERS["dfrlab"]


def rec(slug, when, **over):
    r = {"key": f"dfrlab:{slug}", "lane": "dfrlab", "publisher": "dfrlab", "named_operations": ["storm-1516"],
         "disclosed_at": when, "target_regions": [], "countries_named": [], "platforms": [],
         "url": f"https://dfrlab.org/{slug}/", "disarm": []}
    r.update(over)
    return r


class Merge(unittest.TestCase):
    def test_new_copy_replaces_old_and_unread_records_are_kept(self):
        old = [rec("a", "2026-01-01T00:00:00Z"), rec("b", "2026-02-01T00:00:00Z", countries_named=["FR"])]
        new = [rec("b", "2026-02-01T00:00:00Z", countries_named=["DE"]), rec("c", "2026-03-01T00:00:00Z")]
        out = reporters.merge(REP, new, old)
        self.assertEqual([r["key"] for r in out], ["dfrlab:c", "dfrlab:b", "dfrlab:a"])   # newest first
        self.assertEqual(next(r for r in out if r["key"] == "dfrlab:b")["countries_named"], ["DE"])

    def test_one_record_per_key(self):
        old = [rec("a", "2026-01-01T00:00:00Z"), rec("a", "2026-01-01T00:00:00Z", platforms=["X"])]
        new = [rec("b", "2026-02-01T00:00:00Z"), rec("b", "2026-02-02T00:00:00Z")]
        out = reporters.merge(REP, new, old)
        self.assertEqual(sorted(r["key"] for r in out), ["dfrlab:a", "dfrlab:b"])
        self.assertEqual(next(r for r in out if r["key"] == "dfrlab:b")["disclosed_at"], "2026-02-02T00:00:00Z")

    def test_only_the_stated_rule_drops_earlier_records(self):
        # Kept from earlier runs only when dated on or after the lane's `since` and carrying a link.
        old = [rec("early", "2023-12-31T00:00:00Z"), rec("nolink", "2026-01-01T00:00:00Z", url=""),
               rec("kept", "2026-01-02T00:00:00Z")]
        out = reporters.merge(REP, [], old)
        self.assertEqual([r["key"] for r in out], ["dfrlab:kept"])

    def test_no_previous_and_no_new(self):
        self.assertEqual(reporters.merge(REP, [], None), [])
        self.assertEqual(len(reporters.merge(REP, [rec("a", "2026-01-01T00:00:00Z")], None)), 1)

    def test_merge_is_stable_over_repeated_runs(self):
        first = reporters.merge(REP, [rec(s, f"2026-0{i + 1}-01T00:00:00Z") for i, s in enumerate("abcde")], None)
        again = reporters.merge(REP, first[:2], first)
        self.assertEqual(again, first)


class ReportArchive(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="undertow-archive-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.path = self.dir / "reports.jsonl"

    def lines(self):
        return [json.loads(x) for x in self.path.read_text(encoding="utf-8").splitlines() if x.strip()]

    def test_lines_written_equal_lines_reported(self):
        recs = [rec(s, "2026-01-01T00:00:00Z") for s in "abc"]
        self.assertEqual(archive.append_reports(self.path, recs, "2026-11-20T00:00:00Z"), 3)
        rows = self.lines()
        self.assertEqual([r["id"] for r in rows], ["dfrlab:a", "dfrlab:b", "dfrlab:c"])
        for r in rows:
            self.assertEqual(r["hash"], archive.digest(r["record"]))
            self.assertEqual(r["seen_at"], "2026-11-20T00:00:00Z")

    def test_same_record_twice_in_one_batch_is_one_line(self):
        n = archive.append_reports(self.path, [rec("a", "2026-01-01T00:00:00Z")] * 2, "2026-11-20T00:00:00Z")
        self.assertEqual((n, len(self.lines())), (1, 1))

    def test_private_fields_are_neither_hashed_nor_kept(self):
        r = rec("a", "2026-01-01T00:00:00Z")
        archive.append_reports(self.path, [dict(r, _rest="reporter wording")], "2026-11-20T00:00:00Z")
        row = self.lines()[0]
        self.assertNotIn("_rest", row["record"])
        self.assertNotIn("reporter wording", self.path.read_text(encoding="utf-8"))
        self.assertEqual(archive.append_reports(self.path, [r], "2026-11-21T00:00:00Z"), 0)

    def test_appends_never_rewrite_earlier_lines(self):
        archive.append_reports(self.path, [rec("a", "2026-01-01T00:00:00Z")], "2026-11-20T00:00:00Z")
        before = self.path.read_bytes()
        changed = rec("a", "2026-01-01T00:00:00Z", countries_named=["FR"])
        self.assertEqual(archive.append_reports(self.path, [changed], "2026-11-21T00:00:00Z"), 1)
        self.assertTrue(self.path.read_bytes().startswith(before))
        self.assertEqual(archive.last_hashes(self.path), {"dfrlab:a": archive.digest(changed)})
        # Back to the first content: a new line, since the last line for the id holds the other content.
        self.assertEqual(archive.append_reports(self.path, [rec("a", "2026-01-01T00:00:00Z")], "2026-11-22T00:00:00Z"), 1)
        self.assertEqual(len(self.lines()), 3)

    def test_blank_lines_are_read_past(self):
        archive.append_reports(self.path, [rec("a", "2026-01-01T00:00:00Z")], "2026-11-20T00:00:00Z")
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write("\n\n")
        self.assertEqual(archive.append_reports(self.path, [rec("a", "2026-01-01T00:00:00Z")], "2026-11-21T00:00:00Z"), 0)

    def test_a_damaged_archive_stops_the_run_and_is_not_rewritten(self):
        self.path.write_text('{"id": "dfrlab:a", "hash": "x"\n', encoding="utf-8")
        before = self.path.read_bytes()
        with self.assertRaises(ValueError):
            archive.append_reports(self.path, [rec("b", "2026-01-01T00:00:00Z")], "2026-11-20T00:00:00Z")
        self.assertEqual(self.path.read_bytes(), before)

    def test_nothing_to_write_creates_no_file(self):
        self.assertEqual(archive.run({"generated_at": "2026-11-20T00:00:00Z", "records": {}}, self.dir, ["dfrlab"]), 0)
        self.assertFalse(self.path.exists())

    def test_run_collects_every_named_lane(self):
        snap = {"generated_at": "2026-11-20T00:00:00Z",
                "records": {"dfrlab": [rec("a", "2026-01-01T00:00:00Z")],
                            "checkfirst": [dict(rec("b", "2026-01-01T00:00:00Z"), key="checkfirst:b")],
                            "meta": [dict(rec("m", "2026-01-01T00:00:00Z"), key="meta:m")]}}
        self.assertEqual(archive.run(snap, self.dir, ["dfrlab", "checkfirst"]), 2)
        self.assertEqual({r["id"] for r in self.lines()}, {"dfrlab:a", "checkfirst:b"})


class RawStore(unittest.TestCase):
    def setUp(self):
        self.raw = Path(tempfile.mkdtemp(prefix="undertow-raw-"))
        self.addCleanup(shutil.rmtree, self.raw, True)

    def index(self):
        return [json.loads(x) for x in (self.raw / "index.jsonl").read_text(encoding="utf-8").splitlines()]

    def test_stores_the_bytes_it_hashed_and_logs_every_fetch(self):
        body = b"<rss>one</rss>"
        got, r = fetch.fetch("src", "https://example.test/feed", self.raw, "xml", getter=lambda u, t: body)
        sha = hashlib.sha256(body).hexdigest()
        self.assertEqual((got, r["sha256"], r["bytes"]), (body, sha, len(body)))
        self.assertEqual((self.raw / "src" / f"{sha[:12]}.xml").read_bytes(), body)
        fetch.fetch("src", "https://example.test/feed", self.raw, "xml", getter=lambda u, t: body)
        self.assertEqual(len(list((self.raw / "src").iterdir())), 1)     # same bytes stored once
        self.assertEqual([x["sha256"] for x in self.index()], [sha, sha])   # each fetch logged

    def test_gz_copy_unpacks_to_the_hashed_bytes(self):
        body = b'{"chapters": [1, 2, 3]}' * 50
        _, r = fetch.fetch("src", "https://example.test/x", self.raw, "json", getter=lambda u, t: body, gz=True)
        stored = self.raw / "src" / f"{r['sha256'][:12]}.json.gz"
        self.assertEqual(gzip.decompress(stored.read_bytes()), body)
        self.assertEqual(r["bytes"], len(body))

    def test_request_headers_are_never_recorded(self):
        fetch.fetch("src", "https://example.test/x", self.raw, "json", getter=lambda u, t: b"[]",
                    headers={"Authorization": "Bearer not-a-real-token"})
        text = (self.raw / "index.jsonl").read_text(encoding="utf-8")
        self.assertNotIn("not-a-real-token", text)
        self.assertNotIn("Authorization", text)

    def test_no_raw_dir_writes_nothing(self):
        body, r = fetch.fetch("src", "https://example.test/x", None, "xml", getter=lambda u, t: b"<a/>")
        self.assertEqual(body, b"<a/>")
        self.assertEqual(list(self.raw.iterdir()), [])

    def test_a_failed_fetch_leaves_no_index_line(self):
        def boom(url, timeout):
            raise OSError("connection reset")
        with self.assertRaises(OSError):
            fetch.fetch("src", "https://example.test/x", self.raw, "xml", getter=boom)
        self.assertFalse((self.raw / "index.jsonl").exists())


class HistoryLogDays(unittest.TestCase):
    """The kit's history log (doctrine/kit, history/log/YYYY/MM/DD.jsonl[.gz]) as update.yml's History step writes it."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="undertow-history-")) / "history"
        self.addCleanup(shutil.rmtree, self.root.parent, True)

    @staticmethod
    def feed(*ids):
        return {"type": "FeatureCollection", "program": "undertow", "features": [
            {"type": "Feature", "geometry": None,
             "properties": {"id": i, "program": "undertow", "tier": "routine", "sources": [{"id": "dfrlab"}]}}
            for i in ids]}

    def run_at(self, when, *ids):
        at = history._stamp(when)
        return history.run(self.feed(*ids), self.root, when, {"dfrlab": {"last_ok": at, "checked_at": at}})

    def test_a_late_run_for_a_closed_day_keeps_the_lines_already_there(self):
        """A feed built before midnight and logged after a later run closed that day (history/ is taken from main's
        tip first): its lines join the closed day, and none the day held is lost."""
        utc = timezone.utc
        self.run_at(datetime(2026, 11, 20, 23, 50, tzinfo=utc), "undertow:a")
        self.run_at(datetime(2026, 11, 21, 0, 10, tzinfo=utc), "undertow:a", "undertow:b")      # closes the 20th
        self.run_at(datetime(2026, 11, 20, 23, 55, tzinfo=utc), "undertow:a", "undertow:b", "undertow:c")
        self.run_at(datetime(2026, 11, 21, 1, 0, tzinfo=utc), "undertow:a", "undertow:b", "undertow:c")
        closed = history.log_path(self.root, "2026-11-20", closed=True)
        self.assertFalse(closed.with_suffix("").exists(), "a plain file beside a closed day")
        self.assertEqual(int.from_bytes(closed.read_bytes()[4:8], "little"), 0)
        day = [json.loads(x) for x in gzip.decompress(closed.read_bytes()).decode("utf-8").splitlines()]
        self.assertEqual([(x["change"], x["id"]) for x in day], [("new", "undertow:a"), ("new", "undertow:c")])
        self.assertTrue(all(x["at"].startswith("2026-11-20") for x in day))


if __name__ == "__main__":
    unittest.main()
