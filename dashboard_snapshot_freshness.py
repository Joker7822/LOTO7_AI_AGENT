"""Read-only snapshot backup heartbeat; never modifies evidence."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path

MAX_AGE_MINUTES = 60
MAX_FUTURE_MINUTES = 5


def refresh_required(path: Path, now: datetime) -> bool:
    if now.tzinfo is None:
        raise ValueError("clock must include a timezone")
    try:
        snapshot = json.loads(path.read_text(encoding="utf-8"))
        if snapshot.get("version") != "loto7-ops-snapshot-v1":
            return True
        # An evaluator rollout may publish before its first matching checkpoint.
        # Let the post-research heartbeat retry that missing comparison promptly.
        review = snapshot.get("method_review")
        if isinstance(review, dict) and "recursive" in review and review["recursive"] is None:
            return True
        created = datetime.fromisoformat(snapshot["generated_at_jst"])
        if created.tzinfo is None:
            return True
        minutes = (now - created).total_seconds() / 60
        return minutes >= MAX_AGE_MINUTES or minutes < -MAX_FUTURE_MINUTES
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return True


def equivalent_recent(previous: Path, candidate: Path, now: datetime) -> bool:
    """Retain an honest old snapshot only when all evidence is unchanged.

    Compare everything except creation metadata. Never ignore workflow status,
    state hashes, official issue, R25 progress, warnings or incident tasks.
    Event-only dedup is bounded to 30 minutes; scheduled/manual refreshes
    are not deduplicated by this helper.
    """
    if now.tzinfo is None:
        raise ValueError("clock must include a timezone")
    try:
        def load(path):
            obj = json.loads(path.read_text(encoding="utf-8"))
            if obj["version"] != "loto7-ops-snapshot-v1":
                raise ValueError("unexpected snapshot schema")
            stamp = datetime.fromisoformat(obj["generated_at_jst"])
            if stamp.tzinfo is None:
                raise ValueError("timezone required")
            plan = obj["operations_plan"]
            if (plan["source_commit"] != obj["source_commit"]
                    or plan["snapshot_generated_at_jst"] != obj["generated_at_jst"]):
                raise ValueError("unbound incident plan")
            if not all(k in obj for k in ("state_hashes_sha256", "workflows",
                                         "sources", "r25_oos", "latest_prediction")):
                raise ValueError("missing essential evidence")
            health = obj.get("research_health")
            if health is not None:
                if health["checked_at"] != obj["generated_at_jst"]:
                    raise ValueError("unbound research health")
                health.pop("checked_at")
            for key in ("source_commit", "generated_at_jst"):
                obj.pop(key)
            for key in ("source_commit", "snapshot_generated_at_jst", "computed_at_jst"):
                plan.pop(key)
            return stamp, obj
        old_time, old = load(previous)
        new_time, new = load(candidate)
        age = (now - old_time).total_seconds()
        return (0 <= age < 1800 and old_time <= new_time <= now
                and old == new)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError):
        return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", required=True, type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--github-output", action="store_true")
    mode.add_argument("--is-fresh", action="store_true")
    mode.add_argument("--equivalent-to", type=Path)
    args = parser.parse_args()
    now = datetime.now(timezone.utc)
    if args.equivalent_to is not None:
        same = equivalent_recent(args.snapshot, args.equivalent_to, now)
        print("Equivalent recent snapshot:", str(same).lower())
        return int(not same)
    needed = refresh_required(args.snapshot, now)
    print("Backup snapshot refresh required:", str(needed).lower())
    if args.github_output:
        with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
            output.write("refresh_required=" + str(needed).lower() + "\n")
        return 0
    return int(needed)


if __name__ == "__main__":
    raise SystemExit(main())
