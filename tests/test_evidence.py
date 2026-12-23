"""Evidence checklist (undertow/evidence.py): offline, synthetic records."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from undertow import evidence  # noqa: E402


def rec(publisher, ops=(), origin=(), **kw):
    r = {"publisher": publisher, "named_operations": list(ops), "origin": list(origin)}
    r.update(kw)
    return r


class EvidenceTest(unittest.TestCase):
    def test_meta_technical(self):
        a = rec("meta", counts={"indicators": 12})
        b = rec("meta", counts={})
        c = rec("google")
        evidence.apply([a, b, c])
        self.assertEqual(a["evidence_checklist"]["technical_evidence"]["value"], "yes")
        self.assertEqual(b["evidence_checklist"]["technical_evidence"]["value"], "no")
        self.assertEqual(c["evidence_checklist"]["technical_evidence"]["value"], "not recorded")

    def test_independent_and_government(self):
        meta = rec("meta", ["Doppelganger"], ["RU"])
        meta2 = rec("meta", ["Doppelganger"], ["RU"])  # same group: not independent
        dfr = rec("dfrlab", ["Doppelganger"], activity={"state": "active"})
        eeas = rec("eeas", ["Doppelganger"], ["RU"])
        g7 = rec("watch", ["Doppelganger"], independence_group="watch:g7-rrm",
                 reporter={"name": "G7 Rapid Response Mechanism", "source_type": "government"}, activity={"state": "active"})
        evidence.apply([meta, meta2, dfr, eeas, g7])
        ck = meta["evidence_checklist"]
        self.assertEqual(ck["independent_check"], {"value": "yes", "by": ["DFRLab"]})
        self.assertEqual(ck["government"]["value"], "attributed")
        self.assertEqual(ck["government"]["by"], ["EEAS"])
        self.assertEqual(ck["government"]["also_named_by"], ["G7 Rapid Response Mechanism"])
        self.assertNotIn("evidence_checklist", dfr)   # reported activity: no checklist
        self.assertNotIn("evidence_checklist", g7)
        # EEAS's own disclosure counts itself as the government that states the origin; Meta is the independent check
        ce = eeas["evidence_checklist"]
        self.assertEqual(ce["government"]["value"], "attributed")
        self.assertIn("Meta", ce["independent_check"]["by"])

    def test_alignment_only_government_is_named(self):
        g = rec("eeas", ["Storm-1516"], alignment=["RU"])
        o = rec("openai", ["Storm-1516"])
        evidence.apply([g, o])
        self.assertEqual(o["evidence_checklist"]["government"], {"value": "named", "by": ["EEAS"], "also_named_by": []})
        self.assertEqual(g["evidence_checklist"]["government"]["value"], "named")

    def test_designation_names_without_origin(self):
        t = rec("tiktok", ["Op X"], ["RU"])
        d = rec("ofac", [], operations_via_org=["Op X"], designation={"list": "SDN"})
        evidence.apply([t, d])
        self.assertEqual(t["evidence_checklist"]["government"]["value"], "named")
        self.assertEqual(t["evidence_checklist"]["government"]["by"], ["OFAC"])
        self.assertNotIn("evidence_checklist", d)

    def test_no_operation(self):
        g = rec("google", [], ["CN"])
        evidence.apply([g])
        ck = g["evidence_checklist"]
        self.assertEqual(ck["independent_check"]["value"], "no")
        self.assertIn("note", ck["independent_check"])
        self.assertEqual(ck["government"]["value"], "none")


if __name__ == "__main__":
    unittest.main()
