"""Local, research-only commitments. No future ticket numbers are written or printed."""
import argparse
from datetime import datetime, time, timedelta, timezone
import hashlib
import json
from pathlib import Path

from audit_ledger import active_prediction_rows, rno
from production_pair_ridge import next_pair
from production_roi_cash35_v2 import training_arrays_from_canonical_rows
from research import seat_swap_replay as study

JST = timezone(timedelta(hours=9))
FIRST, LAST = 709, 734
FILES = (
    "research/seat_swap_replay.py", "research/seat_swap_forward.py",
    "research/subset32_draw_replay.py", "research/exclusion_pair_replay.py",
    "production_subset32.py", "production_pair_ridge.py", "production_pair_fixed35.py",
    "production_pair_evidence.py", "production_ticket_geometry35.py",
    "production_roi_cash35_v2.py", "production_roi_cooccurrence35_v4.py",
    "research/roi_cash_agent_v2.py", "research/roi_cash_robust_v3.py",
    "research/roi_cash_cooccurrence_v4.py", "audit_ledger.py", "balanced_uniform_portfolio.py",
)


def digest(data):
    value = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(value.encode()).hexdigest()


def code_identity():
    return {path: hashlib.sha256(Path(path).read_bytes()).hexdigest() for path in FILES}


def compute(prefix):
    main, bonus, payouts = training_arrays_from_canonical_rows(prefix)
    _, _, pair, _ = next_pair(main, bonus)
    arms = study.plans(prefix, main, bonus, payouts, pair)
    hashes = {name: digest([study.VERSION, len(prefix)+1, name, tickets])
              for name, (tickets, _, _) in arms.items()}
    return arms, hashes


def before_cutoff(target, day, now):
    if (type(target) is not int or not FIRST <= target <= LAST or now.tzinfo is None
            or now.astimezone(JST) >= datetime.combine(day, time(17), JST)):
        raise ValueError("outside future protocol or past research cutoff")


def commit(folder):
    rows, sha = study.source()
    source = Path("loto7_agent_output/source_validation.json")
    raw = source.read_bytes()
    proof = json.loads(raw)
    schedule = proof["sources"]["official_schedule"]
    target = len(rows)+1
    day = datetime.fromisoformat(schedule["date"]).date()
    checked = datetime.fromisoformat(proof["checked_at_jst"])
    if (schedule["round"] != target or proof["verification_provenance"]["draw_csv_sha256"] != sha
            or day <= datetime.fromisoformat(rows[-1]["抽せん日"]).date()):
        raise ValueError("schedule or snapshot mismatch")
    before_cutoff(target, day, datetime.now(JST))
    files = code_identity()
    _, hashes = compute(rows)
    if study.source()[1] != sha or source.read_bytes() != raw or code_identity() != files:
        raise ValueError("inputs changed during research commitment")
    now = datetime.now(JST)
    before_cutoff(target, day, now)
    if checked.tzinfo is None or checked > now:
        raise ValueError("invalid source timestamp")
    record = dict(version=study.VERSION, primary=study.PRIMARY, first=FIRST, last=LAST,
                  target=target, scheduled=day.isoformat(), recorded_at_jst=now.isoformat(),
                  source_sha256=sha, prefix_sha256=digest(rows), code_sha256=files,
                  hashes=hashes, issued=False, research_only=True, promotion=False)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder/f"commit_{target}.json"
    with path.open("x", encoding="utf-8") as stream:
        json.dump(record, stream, ensure_ascii=False, indent=2, allow_nan=False)
    return path


def grade(record, rows, issued):
    target = record["target"]
    if (record.get("version") != study.VERSION or record.get("primary") != study.PRIMARY
            or (record.get("first"), record.get("last")) != (FIRST, LAST)
            or record.get("code_sha256") != code_identity() or record.get("issued") is not False
            or record.get("research_only") is not True or record.get("promotion") is not False):
        raise ValueError("protocol or code mismatch")
    day = datetime.fromisoformat(record["scheduled"]).date()
    before_cutoff(target, day, datetime.fromisoformat(record["recorded_at_jst"]))
    if len(rows) < target:
        return {"target": target, "status": "WAIT_FOR_RESULT", "scored": False}
    prefix, actual = rows[:target-1], rows[target-1]
    if (digest(prefix) != record["prefix_sha256"] or actual["抽せん日"] != day.isoformat()
            or actual["回別"] != f"第{target}回"):
        raise ValueError("history or draw date mismatch")
    arms, hashes = compute(prefix)
    if hashes != record["hashes"]:
        raise ValueError("pre-draw layout commitment mismatch")
    tickets = sorted([r for r in issued if rno(r["target_round"]) == target], key=lambda r: int(r["ticket"]))
    if (len(tickets) != 5 or [r["ticket"] for r in tickets] != list("12345")
            or any(r["data_sha256"] != record["source_sha256"] for r in tickets)
            or len({r["model_version"] for r in tickets}) != 1
            or "+pair-ridge-fixed-v1+" not in tickets[0]["model_version"]
            or "|".join(r["predicted_numbers"] for r in tickets) != study.pack(arms["fixed"][0])):
        raise ValueError("the official five-ticket baseline is missing or differs")
    stamps = {datetime.fromisoformat(r["prediction_created_at_jst"]) for r in tickets}
    if len(stamps) != 1:
        raise ValueError("inconsistent production timestamps")
    stamp = stamps.pop()
    if (stamp.tzinfo is None or stamp.astimezone(JST).date() != day
            or not time(13) <= stamp.astimezone(JST).time() < time(17)):
        raise ValueError("invalid production timestamp")
    return dict(target=target, status="SCORED", scored=True, primary=study.PRIMARY,
                research_only=True, promotion=False,
                results={a: study.evaluate(p[0], actual) for a, p in arms.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("commit", "grade"))
    parser.add_argument("--folder", required=True, type=Path)
    args = parser.parse_args()
    if args.mode == "commit":
        print(commit(args.folder))
        return
    rows, sha = study.source()
    out = Path("loto7_agent_output")
    issued = active_prediction_rows(out/"predictions.csv", out/"prediction_corrections.csv")
    results = []
    for path in sorted(args.folder.glob("commit_*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        if path.name != f"commit_{record['target']}.json":
            raise ValueError("invalid record filename")
        results.append(grade(record, rows, issued))
    if not results or study.source()[1] != sha:
        raise ValueError("no commitments or source changed")
    print(json.dumps(results, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
