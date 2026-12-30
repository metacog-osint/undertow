"""What the method says about the program's own files agrees with those files."""
from __future__ import annotations

import re
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "doctrine" / "kit" / "python")]
from undertow import disarm  # noqa: E402


def words(path: str) -> str:
    """A document as one line, so that a sentence is found wherever it wraps."""
    return re.sub(r"\s+", " ", (ROOT / path).read_text(encoding="utf-8"))


def dmy(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day} {d:%b %Y}"


class Method(unittest.TestCase):
    def test_the_dates_of_the_rule_review_are_the_register_s(self):
        method, table = words("doctrine/method.md"), disarm.rules()
        rules, review = table["rules"], table["review"]
        narrowed = [r["id"] for r in rules if r.get("changed")]
        self.assertEqual(len(narrowed), 2)
        self.assertIn(f"An analyst reviewed the rule table on {dmy(review['reviewed_on'])} (UTC).** The review kept "
                      f"{len(rules) - len(narrowed)} rules as drafted. It narrowed the other two,", method)
        self.assertIn(f"All {len(rules)} rules were accepted on {dmy(review['accepted_on'])},", method)


if __name__ == "__main__":
    unittest.main()
