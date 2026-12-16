"""Read-only, aggregate-only R25 monitoring. Never expose research tickets."""
from datetime import date, datetime, time
from pathlib import Path

from research.r25_prospective import (
    FIRST, LAST, COUNT, ARMS, JST, registration, validate_archive,
)
from first_prize_research import sha_bytes


def project(root: Path, source: dict, now: datetime):
    folder = root / "research/r25_oos"
    base = {"version": "dashboard-r25-oos-v1", "first_target": FIRST,
            "last_target": LAST, "horizon": COUNT, "authorizes_promotion": False,
            "actual_purchase_verified": False}
    if not (folder / "registration.json").is_file():
        return {**base, "status": "not_registered"}, {}
    try:
        reg = registration(root)
        freezes, grades = validate_archive(folder, reg)
        latest = source["latest"]["round"]
        if type(latest) is not int or source.get("status") != "ok" or source.get("verification") != "verified_two_result_sources":
            raise ValueError("untrusted source")
        if any(t > latest + 1 for t in freezes) or any(t > latest for t in grades):
            raise ValueError("archive ahead of verified results")
        hashes = {str(p.relative_to(root)): sha_bytes(p.read_bytes())
                  for p in sorted(folder.glob("*.json"))}
        missed = [t for t in range(FIRST, min(latest, LAST)+1) if t not in freezes]
        schedule = source.get("sources", {}).get("official_schedule", {})
        target = latest + 1
        local = now.astimezone(JST)
        if FIRST <= target <= LAST and schedule.get("round") == target:
            draw = date.fromisoformat(schedule["date"])
            if target not in freezes and (local.date() > draw or
                    (local.date() == draw and local.time() >= time(17))):
                missed.append(target)
        ungraded = sorted(t for t in freezes if t <= latest and t not in grades)
        incomplete = sorted(t for t,g in grades.items() if any(g["payouts"][a] is None for a in ARMS))
        complete = sorted(set(grades) - set(incomplete))
        cash = {}
        for arm in ARMS:
            total = sum(grades[t]["payouts"][arm] for t in complete)
            cost = len(complete)*1500
            cash[arm] = {"payout_yen": total if complete else None,
                         "reference_cost_yen": cost if complete else None,
                         "roi": total/cost if cost else None}
        status = ("attention" if missed or ungraded or incomplete else
                  "complete" if len(complete)==COUNT else "active" if freezes else "awaiting_first_freeze")
        return {**base, "status": status, "registration_integrity": True,
                "frozen": len(freezes), "graded": len(grades), "complete_grades": len(complete),
                "missed_freeze_targets": missed, "ungraded_targets": ungraded,
                "incomplete_payout_targets": incomplete, "arms": cash,
                "future_skill_confirmed": False}, hashes
    except (OSError, ValueError, TypeError, KeyError, OverflowError):
        # Isolate research corruption from public production telemetry.
        return {**base, "status": "invalid_or_unverified", "registration_integrity": False}, {}
