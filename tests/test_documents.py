"""What the method and the README say about the program's own files agrees with those files."""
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


class Readme(unittest.TestCase):
    def test_every_check_it_lists_runs_before_the_deploy_and_can_stop_it(self):
        flow = (ROOT / ".github" / "workflows" / "update.yml").read_text(encoding="utf-8")
        steps = re.split(r"(?m)^      - ", flow.split("    steps:", 1)[1])[1:]
        names = [re.match(r"(?:name|uses): (.*)", s).group(1) for s in steps]
        deploy = next(i for i, n in enumerate(names) if n.startswith("Deploy site/"))
        self.assertNotRegex(steps[deploy], r"(?m)^        if:")        # it runs only when every step before it passed
        for command in ("python -m unittest discover -s tests", "python doctrine/kit/tic.py registers doctrine",
                        "python doctrine/kit/tic.py kitcheck", "python tools/undertow.py check",
                        "python doctrine/kit/tic.py lint site/data/feed.geojson --doctrine doctrine"):
            at = [i for i, s in enumerate(steps) if re.search(rf"(?m)^ *(?:run: )?{re.escape(command)}$", s)]
            self.assertTrue(at and at[0] < deploy, command)
            for i in at:
                self.assertNotIn("continue-on-error", steps[i], command)
        # The scan is the last thing done to the data: it runs again on the step before the feed is linted and deployed.
        last = max(i for i, s in enumerate(steps) if "python tools/undertow.py check" in s)
        self.assertGreater(last, next(i for i, n in enumerate(names) if n.startswith("History")))

    def test_the_line_it_points_to_is_in_the_method_section(self):
        self.assertIn("(https://undertow.theintelligence.company/#method)", words("README.md"))
        page = (ROOT / "site_src" / "index.html").read_text(encoding="utf-8")
        self.assertIn('<p id="review-n"></p>', page.split('id="method"', 1)[1].split("</section>", 1)[0])


if __name__ == "__main__":
    unittest.main()
