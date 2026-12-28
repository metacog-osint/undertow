"""Evidence checklist for each disclosure: what stands behind the publisher's origin, as recorded facts.

Three yes-or-no questions, shown beside our confidence in origin. They describe the evidence Undertow holds; they are
not a score and change no confidence level (the idea of a per-case attribution checklist comes from DFRLab's FIAT;
the questions and rules here are Undertow's own).

1. Technical evidence published: did the publisher publish technical indicators with the disclosure? Only Meta's
   lane reads this (its indicator files, counted, never kept). For every other publisher the answer is "not
   recorded": Undertow does not read whether they did.
2. Independent check: does a publisher outside this one's independence group, and not a government, name the same
   operation? (A platform or a researcher; the reporter lanes and the watch register count.)
3. Government: does a government publisher (EEAS, the G7 Rapid Response Mechanism, OFAC, the Council of the EU)
   name the same operation, and does it state an origin? "attributed" when it states one, "named" when it names the
   operation without one (alignment only, or a designation, which is a legal act and not an origin), "none" when no
   government names it.

Only disclosures (platform and EEAS lanes) get a checklist. Reported-activity and designation items carry none.
"""
from __future__ import annotations

DISCLOSURE_LANES = ("meta", "google", "openai", "anthropic", "tiktok", "eeas")
GOVERNMENT_GROUPS = {"eu-eeas", "us-treasury-ofac", "eu-council"}
LABEL = {"meta": "Meta", "google": "Google", "openai": "OpenAI", "anthropic": "Anthropic", "tiktok": "TikTok",
         "eu-eeas": "EEAS",
         "dfrlab": "DFRLab", "checkfirst": "CheckFirst", "correctiv": "CORRECTIV", "us-treasury-ofac": "OFAC",
         "eu-council": "Council of the EU"}
GROUP = {"meta": "meta", "google": "google", "openai": "openai", "anthropic": "anthropic", "tiktok": "tiktok",
         "eeas": "eu-eeas",
         "dfrlab": "dfrlab", "checkfirst": "checkfirst", "correctiv": "correctiv", "ofac": "us-treasury-ofac",
         "eusanctions": "eu-council"}
BASIS = ("Undertow's evidence checklist: recorded facts, not a score; it changes no confidence level. "
         "Technical evidence is read for Meta only.")


def _group(r: dict) -> str:
    return r.get("independence_group") or GROUP.get(r.get("publisher"), r.get("publisher") or "")


def _label(r: dict) -> str:
    rep = r.get("reporter")
    if isinstance(rep, dict) and rep.get("name"):
        return rep["name"]
    return LABEL.get(_group(r), _group(r))


def _government(r: dict) -> bool:
    rep = r.get("reporter")
    return _group(r) in GOVERNMENT_GROUPS or (isinstance(rep, dict) and rep.get("source_type") == "government")


def _ops(r: dict) -> set[str]:
    return set(r.get("named_operations") or []) | set(r.get("operations_via_org") or [])


def technical(r: dict) -> dict:
    if r.get("publisher") != "meta":
        return {"value": "not recorded", "note": "Undertow does not read this for this publisher"}
    n = (r.get("counts") or {}).get("indicators")
    if n:
        return {"value": "yes", "note": f"{n} indicators in Meta's published files; Undertow counts them and keeps none"}
    return {"value": "no", "note": "no indicator file published with this network"}


def apply(records: list[dict]) -> None:
    """Set r['evidence_checklist'] in place on every disclosure record."""
    by_op: dict[str, list[dict]] = {}
    for r in records:
        for op in _ops(r):
            by_op.setdefault(op, []).append(r)
    for r in records:
        if r.get("publisher") not in DISCLOSURE_LANES or r.get("activity") or r.get("designation"):
            continue
        mine = _group(r)
        ops = sorted(_ops(r))
        indep, gov_attr, gov_named = set(), set(), set()
        if _government(r):
            (gov_attr if r.get("origin") else gov_named).add(_label(r))
        for op in ops:
            for o in by_op.get(op, []):
                if o is r or _group(o) == mine:
                    continue
                if _government(o):
                    (gov_attr if o.get("origin") else gov_named).add(_label(o))
                else:
                    indep.add(_label(o))
        gov_named -= gov_attr
        if gov_attr:
            gov = {"value": "attributed", "by": sorted(gov_attr), "also_named_by": sorted(gov_named)}
        elif gov_named:
            gov = {"value": "named", "by": sorted(gov_named), "also_named_by": []}
        else:
            gov = {"value": "none", "by": [], "also_named_by": []}
        r["evidence_checklist"] = {
            "technical_evidence": technical(r),
            "independent_check": {"value": "yes" if indep else "no", "by": sorted(indep),
                                  **({} if ops else {"note": "the disclosure names no operation Undertow tracks"})},
            "government": gov,
            "basis": BASIS,
        }
