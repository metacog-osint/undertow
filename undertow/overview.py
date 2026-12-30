"""What the page says about the register as a whole, computed from the build and published in data/snapshot.json.

finding() opens the page. It sets the takedowns that Google listed in the closed quarters of the newest year against the
same quarters of the year before, on the baseline's counts (baseline.dismantled), and its limit is written with it. It
counts takedowns because Google can list one campaign in several months, and does not say which entries belong together.
Every word of change follows the numbers, so the sentences stay true when a count rises, falls, stays level or is zero.
There is no finding while one of the quarters is missing in either year.

review() counts how many of the feed's items an analyst has read.
"""
from __future__ import annotations

from .targets import MACHINE_READ

SPANS = {1: "the first quarter", 2: "the first two quarters", 3: "the first three quarters"}


def _of(n: int, total: int) -> str:
    return f"{n:,} of the {total:,}" if n else f"none of the {total:,}"


def _russia(was: int, now: int, all_was: int, all_now: int) -> str:
    if was == now:
        return f"The number it linked to Russia stayed at {now:,}." if now else "It linked none of them to Russia in either year."
    # "less" compares the two changes as shares of their own starting number, when both go the same way.
    less = (now - was) * (all_now - all_was) > 0 and abs(now - was) * all_was < abs(all_now - all_was) * was
    return (f"The number it linked to Russia {'rose' if now > was else 'fell'}{' less,' if less else ''} "
            f"from {was:,} to {now:,}.")


def _limit(was: int, now: int, all_was: int, all_now: int) -> str:
    """The finding's limit: Google chose what to list, a campaign can be in the list more than once, and some of the change
    can be takedowns linked to no country."""
    chose = "These are the takedowns that Google chose to list, and one campaign can have several."
    if not now:
        return chose + " Google linked each takedown to a country" + (
            f". The year before, it did not link {_of(was, all_was)} to one." if was else ".")
    if all_now > all_was and now > was:
        # Where the takedowns with a linked country did not rise at all, the rise is wholly the others.
        part = "Part of the rise" if now - was < all_now - all_was else "The whole rise"
        return (f"{chose} {part} comes from takedowns that Google did not link to a country ({_of(now, all_now)}, against "
                f"{_of(was, all_was)}).")
    return f"{chose} Google did not link {_of(now, all_now)} to a country, against {_of(was, all_was)} a year earlier."


def finding(base: dict) -> dict | None:
    """Google's closed quarters of the newest year against the same quarters of the year before: every takedown listed,
    those linked to Russia, and those with no linked country. None when a quarter is missing in either year."""
    periods = {p["key"]: p for p in ((base.get("dismantled") or {}).get("google") or {}).get("periods") or [] if p["closed"]}
    if not periods:
        return None
    year = int(max(periods)[:4])
    quarters = sorted(int(k[-1]) for k in periods if k.startswith(f"{year}-"))
    keys = [[f"{y}-Q{q}" for q in quarters] for y in (year - 1, year)]
    if quarters != list(range(1, len(quarters) + 1)) or not all(k in periods for k in keys[0]):
        return None

    def both(count):
        return [sum(count(periods[k]) for k in ks) for ks in keys]
    was, now = both(lambda p: p["items"])
    russia = both(lambda p: p["origin"].get("RU", 0))
    missing = both(lambda p: p["origin"].get("none", 0))
    n = len(quarters)
    span, same = ((f"{SPANS[n]} of {year}", f"the same quarter{'s' if n > 1 else ''} of {year - 1}") if n < 4
                  else (str(year), str(year - 1)))
    unit = "takedown of an influence campaign" if now == 1 else "takedowns of influence campaigns"
    listed = f"Google listed {now:,} {unit} for {span}, "
    listed += f"{'up' if now > was else 'down'} from {was:,} for {same}." if now != was else f"as many as for {same}."
    return {"publisher": "google", "year": year, "quarters": quarters,
            "takedowns": {"now": now, "before": was}, "linked_to_russia": {"now": russia[1], "before": russia[0]},
            "no_linked_country": {"now": missing[1], "before": missing[0]},
            "text": f"{listed} {_russia(*russia, was, now)}", "limit": _limit(*missing, was, now)}


def review(feed_doc: dict, records: list[dict]) -> dict:
    """How many of the feed's items an analyst has read against their source, in full or in part (`human_review` other
    than "none"), out of how many. `machine_read_twice` lists the publishers whose rows were entered by machine from
    their reports and read a second time by machine (the register's `reviewed_by` and `checked_by`)."""
    marks = [f["properties"]["human_review"] for f in feed_doc["features"]]
    registers = {r["publisher"]: r["register"] for r in records if r.get("register")}
    return {"read": sum(m != "none" for m in marks), "total": len(marks),
            "machine_read_twice": sorted(p for p, reg in registers.items()
                                         if reg.get("reviewed_by") == MACHINE_READ and reg.get("checked_by"))}
