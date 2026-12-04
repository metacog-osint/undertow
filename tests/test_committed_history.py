"""The committed history/ files and config registers: well-formed, and consistent with each other.

    python -m unittest discover -s tests

history/ is written by the update run and committed to main. A broken write there (a lost log line, a state that
no longer matches its log, an archive line whose hash does not match its record) would otherwise go unseen until
someone read the history back.
"""
from __future__ import annotations

import gzip
import json
import re
import sys
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HIST = ROOT / "history"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "doctrine" / "kit" / "python"))

from undertow import archive, reporters  # noqa: E402

FORMAT = "tic-history/1"
CHANGES = {"new", "changed", "ended", "edited"}
# Fields that would hold a reporter's own words. (Early lines carry Undertow's own "title", and "summary": null.)
REPORTER_TEXT = ("description", "author", "creator", "categories", "content")


def refuse(c):
    raise ValueError(f"non-finite number {c}")


def strict(text: str):
    return json.loads(text, parse_constant=refuse)


def stamp(s) -> datetime:
    if not isinstance(s, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", s):
        raise ValueError(f"not a UTC timestamp: {s!r}")
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def log_files() -> list[Path]:
    return sorted(HIST.glob("log/*/*/*.jsonl.gz")) + sorted(HIST.glob("log/*/*/*.jsonl"))


def day_of(p: Path) -> str:
    return f"{p.parent.parent.name}-{p.parent.name}-{p.name[:2]}"


def log_lines() -> list[tuple[Path, dict]]:
    out = []
    for p in log_files():
        raw = p.read_bytes()
        text = gzip.decompress(raw).decode("utf-8") if p.suffix == ".gz" else raw.decode("utf-8")
        out += [(p, strict(x)) for x in text.splitlines() if x.strip()]
    return out


@unittest.skipUnless((HIST / "state.json").exists(), "no history/ committed")
class HistoryLog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.state = strict((HIST / "state.json").read_text(encoding="utf-8"))
        cls.lines = log_lines()

    def test_state_header(self):
        s = self.state
        self.assertEqual(s["format"], FORMAT)
        self.assertLessEqual(stamp(s["since"]), stamp(s["updated_at"]))
        self.assertIsInstance(s["open"], dict)

    def test_state_entries_are_keyed_by_their_item(self):
        updated = stamp(self.state["updated_at"])
        for k, e in self.state["open"].items():
            p = e["item"]["properties"]
            self.assertEqual(k, p.get("subject_id") or p["id"], k)
            self.assertEqual(p["program"], "undertow", k)
            self.assertEqual(p["contract"], "tic-feed/2", k)
            self.assertRegex(e["hash"], r"^[0-9a-f]{16}$", k)
            self.assertLessEqual(stamp(e["first_seen"]), stamp(e["last_seen"]), k)
            self.assertLessEqual(stamp(e["last_seen"]), updated, k)
            self.assertTrue(e.get("lane"), k)

    def test_closed_days_are_gzipped_once_with_no_timestamp(self):
        for p in sorted(HIST.glob("log/*/*/*.jsonl.gz")):
            raw = p.read_bytes()
            self.assertEqual(raw[:2], b"\x1f\x8b", p.name)
            self.assertEqual(int.from_bytes(raw[4:8], "little"), 0, f"{p}: gzip header carries a time")
            self.assertFalse(p.with_suffix("").exists(), f"{p}: a plain file beside a closed day")

    def test_log_lines_well_formed_and_in_their_days_file(self):
        self.assertTrue(self.lines)
        for p, x in self.lines:
            where = f"{p.relative_to(HIST)}: {x.get('id')}"
            self.assertEqual(x["format"], FORMAT, where)
            self.assertIn(x["change"], CHANGES, where)
            self.assertEqual(x["program"], "undertow", where)
            self.assertEqual(x["at"][:10], day_of(p), where)
            stamp(x["at"])
            self.assertLessEqual(stamp(x["first_seen"]), stamp(x["last_seen"]), where)
            if x["change"] == "edited":
                # kit 0.6.20 --log-edits: the changed fields only, never the full item
                self.assertNotIn("item", x, where)
                self.assertTrue(x.get("fields") or x.get("removed"), where)
                self.assertTrue(x.get("was_hash") and x.get("hash"), where)
                continue
            self.assertEqual(x["item"]["properties"]["id"], x["id"], where)
            if x["change"] == "ended":
                stamp(x["ended_at"])
            if x["change"] == "changed":
                self.assertIn("was", x, where)

    def test_log_replays_to_the_open_state(self):
        """Every item open in state.json was logged new and not ended since, and nothing the log leaves open is
        missing from the state: a lost log line or a lost state row shows here."""
        open_now: set[str] = set()
        problems = []
        for p, x in sorted(self.lines, key=lambda t: t[1]["at"]):
            k = x.get("subject_id") or x["id"]
            if x["change"] == "new":
                if k in open_now:
                    problems.append(f"{x['at']} new for an item already open: {k}")
                open_now.add(k)
            elif x["change"] == "ended":
                if k not in open_now:
                    problems.append(f"{x['at']} ended an item not open: {k}")
                open_now.discard(k)
            elif k not in open_now:
                problems.append(f"{x['at']} changed an item not open: {k}")
        state = set(self.state["open"])
        problems += [f"open in state.json, never logged new: {k}" for k in sorted(state - open_now)]
        problems += [f"left open by the log, missing from state.json: {k}" for k in sorted(open_now - state)]
        self.assertEqual(problems[:20], [])

    def test_last_logged_time_is_not_after_the_state(self):
        if self.lines:
            self.assertLessEqual(max(stamp(x["at"]) for _, x in self.lines), stamp(self.state["updated_at"]))


@unittest.skipUnless((HIST / "reports.jsonl").exists(), "no report archive committed")
class ReportArchive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        text = (HIST / "reports.jsonl").read_text(encoding="utf-8")
        cls.rows = [strict(x) for x in text.splitlines() if x.strip()]
        cls.text = text

    def test_lines_end_with_a_newline(self):
        self.assertTrue(self.text == "" or self.text.endswith("\n"))

    def test_each_line_matches_its_record(self):
        for r in self.rows:
            rec = r["record"]
            self.assertEqual(r["id"], rec["key"])
            self.assertEqual(r["hash"], archive.digest(rec), r["id"])
            stamp(r["seen_at"])
            self.assertIn(rec["lane"], reporters.REPORTERS, r["id"])
            self.assertTrue(rec["url"].startswith(reporters.REPORTERS[rec["lane"]].link_prefix), r["id"])

    def test_no_line_repeats_the_content_before_it(self):
        last = {}
        for r in self.rows:
            self.assertNotEqual(last.get(r["id"]), r["hash"], f"{r['id']} archived twice unchanged")
            last[r["id"]] = r["hash"]

    def test_no_reporter_text_kept(self):
        for r in self.rows:
            for f in REPORTER_TEXT:
                self.assertNotIn(f, r["record"], r["id"])
            self.assertIsNone(r["record"].get("summary"), r["id"])
            self.assertTrue(all(d.get("phrase") is None for d in r["record"].get("disarm") or []), r["id"])


class CommittedJson(unittest.TestCase):
    def test_config_and_doctrine_json_parse_strictly(self):
        files = sorted((ROOT / "config").rglob("*.json")) + sorted((ROOT / "doctrine").glob("*.json"))
        self.assertTrue(files)
        for p in files:
            with self.subTest(file=str(p.relative_to(ROOT))):
                strict(p.read_text(encoding="utf-8"))

    def test_tracked_operations_have_unique_ids_and_names(self):
        ops = json.loads((ROOT / "config" / "operations.json").read_text(encoding="utf-8"))["operations"]
        ids = [o["id"] for o in ops]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all(o.get("name") for o in ops))


if __name__ == "__main__":
    unittest.main()
