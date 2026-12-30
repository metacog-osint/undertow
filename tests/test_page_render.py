"""What the page prints from the built data: site_src/app.js drawn in Node (tests/page_render.py) on small made-up
snapshots, and on baselines computed as the build computes them."""
from __future__ import annotations

import html
import re
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "doctrine" / "kit" / "python"), str(ROOT / "tests")]
import page_render  # noqa: E402
from undertow import baseline  # noqa: E402

TODAY = date(2026, 12, 30)


def item(publisher="openai", **over):
    row = {"id": f"UT-{publisher}-1", "publisher": publisher, "title": "A network", "period": None,
           "disclosed_at": "2026-12-15T00:00:00Z", "disclosed_precision": "day", "origin": [], "alignment": [],
           "targets": [], "target_regions": [], "countries_named": [], "named_operations": [], "disarm": [], "counts": {},
           "summary": "", "disclosure": {"id": f"{publisher}:x", "title": "A report"}, "url": "https://example.org/",
           "orgs": [], "corroborated_by": [], "confidence": None, "evidence": None, "activity": None,
           "designation": None, "withheld": 0}
    return {**row, **over}


def snapshot(**over):
    page = {"generated_at": "2026-12-30T07:54:34Z", "method_version": "undertow-1.1", "disarm_version": "1.6.1",
            "disarm_rules_status": "reviewed", "lanes": {}, "extra": {}, "items": [item()], "events": [], "rules": [],
            "operations": [],
            "country_names": {"RU": "Russia", "IN": "India", "IR": "Iran", "CN": "China", "AZ": "Azerbaijan"}}
    return {**page, **over}


def google(year, q, origins, published="2026-07-31"):
    """Records of one Google bulletin, one entry per item of `origins` (None for an entry without a linked country)."""
    return [{"key": f"google:{year}-{q}:{i}", "publisher": "google", "lane": "google", "origin": [c] if c else [],
             "disclosure": {"id": f"google:{year}-q{q}"}, "disclosed_at": f"{published}T00:00:00Z"}
            for i, c in enumerate(origins)]


def register(*counts) -> dict:
    """A counts register of the older bulletin from Q1 2024 on, every entry linked to Russia."""
    return {"pages": [{"year": 2024 + i // 4, "quarter": i % 4 + 1, "url": "", "updated": None, "unparsed": 0,
                       "entries": [{"origin": ["RU"]}] * n} for i, n in enumerate(counts)]}


def text(fragment: str) -> str:
    """The words a reader sees: tags gone, entities read, spaces joined."""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def table(drawn: dict, publisher: str) -> tuple[str, list[list[str]]]:
    """The text above a publisher's table under "Dismantled", and the table's rows of cells."""
    part = drawn["baseline"].split(f'<h5><span class="pub pub-{publisher}">', 1)[1].split("<h5>", 1)[0]
    above, rest = part.split("<table", 1)
    rows = [re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", r, re.S)
            for r in re.findall(r"<tr>(.*?)</tr>", rest.split("</table>", 1)[0], re.S)]
    return text(above.split("</h5>", 1)[1]), [[text(c) for c in r] for r in rows]


@unittest.skipUnless(page_render.NODE, "Node is not installed")
class BaselineTables(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        recs = (google(2026, 1, ["RU"] * 8 + [None], "2026-05-08")
                + google(2026, 2, [None] * 9 + ["RU", "RU", "RU", "IN", "IN", "IR", "CN", "AZ"])
                + [{"key": f"o{i}", "publisher": "openai", "lane": "openai", "origin": origin, "disclosure": {"id": "o"},
                    "disclosed_at": when} for i, (when, origin) in enumerate([
                        ("2026-10-15T00:00:00Z", []), ("2026-08-15T00:00:00Z", []), ("2026-08-16T00:00:00Z", []),
                        ("2026-08-17T00:00:00Z", ["RU"])])])
        cls.base = baseline.build(recs, TODAY, register(3, 3, 4, 5, 3, 4, 5, 6))
        cls.drawn = page_render.draw(snapshot(), cls.base)

    def test_googles_table_says_where_its_two_bulletins_join(self):
        above, rows = table(self.drawn, "google")
        self.assertEqual(above, self.base["dismantled"]["google"]["series"]["note"])
        self.assertIn("up to Q4 2025 come from Google's older TAG Bulletin", above)
        self.assertEqual(rows[0][:4], ["Period", "Items", "Entries that name a linked country", "Top origins"])

    def test_googles_table_counts_the_entries_that_name_a_linked_country(self):
        rows = {r[0]: r for r in table(self.drawn, "google")[1]}
        self.assertEqual(rows["Q2 2026 bulletin"][1:3], ["17", "8 (inside, 3 to 8)"])
        self.assertEqual(rows["Q2 2026 bulletin"][-1], "above")
        self.assertEqual(rows["Q1 2026 bulletin"][1:3], ["9", "8 (above, 3 to 6)"])
        self.assertEqual(rows["Q4 2025 bulletin"][1:3], ["6", "6"])            # no 8 earlier periods, so no range

    def test_an_entry_without_an_origin_is_never_listed_as_a_country(self):
        """Google's table has a column for them. The other tables count them after the countries."""
        rows = {r[0]: r for r in table(self.drawn, "google")[1]}
        self.assertEqual(rows["Q2 2026 bulletin"][3], "Russia 3, India 2, Azerbaijan 1, China 1")
        self.assertEqual({r[0]: r[2] for r in table(self.drawn, "openai")[1][1:]},
                         {"2026-Q4": "no origin stated 1", "2026-Q3": "Russia 1 ; no origin stated 2"})

    def test_other_tables_have_no_such_column(self):
        above, rows = table(self.drawn, "openai")
        self.assertEqual((above, rows[0][:3]), ("", ["Period", "Items", "Top origins"]))

    def test_an_open_period_below_its_range_is_not_called_inside(self):
        """A bulletin published inside its quarter can still gain entries, so it is not rated below its range, and the
        page does not say that it is inside it."""
        recs = (google(2026, 1, ["RU"] * 5, "2026-05-08") + google(2026, 2, ["RU"] * 5)
                + google(2026, 3, ["RU"], "2026-08-20"))
        base = baseline.build(recs, TODAY, register(*[4] * 8))
        rows = {r[0]: r for r in table(page_render.draw(snapshot(), base), "google")[1]}
        self.assertEqual(rows["Q3 2026 bulletin"][2], "1 (not rated yet, 4 to 5)")
        self.assertEqual(rows["Q3 2026 bulletin"][-1], "not rated yet (still being filled)")


if __name__ == "__main__":
    unittest.main()
