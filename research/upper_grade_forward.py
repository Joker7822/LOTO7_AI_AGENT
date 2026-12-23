"""Research-only comparison. Keep the earlier commitments intact and publish no tickets."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from audit_ledger import active_prediction_rows
from production_pair_ridge import next_pair
from production_roi_cash35_v2 import training_arrays_from_canonical_rows
from research import seat_swap_forward as prior
from research import upper_grade_replay as current


def identity():
    paths = ("research/upper_grade_replay.py", "research/upper_grade_forward.py")
    return {p: hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in paths}


def forecast(prefix):
    """Rebuild just the 104 actual comparisons needed by the gate, without stored scores."""
    past = current.replay(prefix, final_window_only=True)
    main, bonus, payouts = training_arrays_from_canonical_rows(prefix)
    pair = next_pair(main, bonus)[2]
    layouts = current.decisions(prefix, main, bonus, payouts, pair, past)
    return layouts, current.gate_open(past)


def commitment(prefix, earlier):
    target = len(prefix)+1
    if earlier["target"] != target or earlier["prefix_sha256"] != prior.digest(prefix):
        raise ValueError("source prefix does not match earlier commitment")
    layouts, enabled = forecast(prefix)
    for name in ("fixed", "swap2"):
        if prior.digest([prior.study.VERSION, target, name, layouts[name][0]]) != earlier["hashes"][name]:
            raise ValueError("baseline or earlier model mismatch")
    hashes = {name: prior.digest([current.VERSION, target, name, tickets, moves])
              for name, (tickets, moves) in layouts.items()}
    return layouts, dict(hashes=hashes, gate_enabled=enabled)


def commit(folder, previous_record=None):
    rows, sha = current.previous.source()
    target = len(rows)+1
    path = folder/f"upper_{target}.json"
    if path.exists():
        raise FileExistsError(path)
    if previous_record is None:
        with TemporaryDirectory() as scratch:
            earlier = json.loads(prior.commit(Path(scratch)).read_text(encoding="utf-8"))
    else:
        earlier = json.loads(previous_record.read_text(encoding="utf-8"))
    schedule = json.loads(Path("loto7_agent_output/source_validation.json").read_text(
        encoding="utf-8"))["sources"]["official_schedule"]
    if (earlier["source_sha256"] != sha or earlier["target"] != target
            or schedule["round"] != target or schedule["date"] != earlier["scheduled"]):
        raise ValueError("snapshot or next draw mismatch")
    day = datetime.fromisoformat(earlier["scheduled"]).date()
    prior.before_cutoff(target, day, datetime.now(prior.JST))
    if prior.grade(earlier, rows, [])["status"] != "WAIT_FOR_RESULT":
        raise ValueError("cannot add a commitment after the draw")
    files = identity()
    _, proof = commitment(rows, earlier)
    if (current.previous.source()[1] != sha or files != identity()
            or prior.code_identity() != earlier["code_sha256"]):
        raise ValueError("code or verified source changed")
    now = datetime.now(prior.JST)
    prior.before_cutoff(target, day, now)
    if datetime.fromisoformat(earlier["recorded_at_jst"]) > now:
        raise ValueError("inconsistent research timestamp")
    record = dict(version=current.VERSION, target=target, primary=current.PRIMARY, earlier=earlier,
                  code=files, recorded_at_jst=now.isoformat(), research_only=True,
                  production_promotion=False, issued=False, **proof)
    folder.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        json.dump(record, stream, ensure_ascii=False, indent=2, allow_nan=False)
    return path


def grade(record, rows, issued):
    target, earlier = record["target"], record["earlier"]
    stamp = datetime.fromisoformat(record["recorded_at_jst"])
    prior.before_cutoff(target, datetime.fromisoformat(earlier["scheduled"]).date(), stamp)
    if (record.get("version") != current.VERSION or record.get("primary") != current.PRIMARY
            or record.get("code") != identity() or record.get("research_only") is not True
            or record.get("issued") is not False or record.get("production_promotion") is not False
            or earlier["target"] != target or datetime.fromisoformat(earlier["recorded_at_jst"]) > stamp
            or set(record["hashes"]) != set(current.ARMS)):
        raise ValueError("invalid upper-grade commitment")
    # This independently verifies the 5 official tickets, date, model, history and publication time.
    base = prior.grade(earlier, rows, issued)
    if not base["scored"]:
        return base
    layouts, proof = commitment(rows[:target-1], earlier)
    if any(record.get(k) != v for k,v in proof.items()):
        raise ValueError("pre-draw selection mismatch")
    results = {name: current.evaluate(tickets, rows[target-1])
               for name, (tickets, _) in layouts.items()}
    if any(results[k] != base["results"][k] for k in ("fixed", "swap2")):
        raise ValueError("reference scoring mismatch")
    return dict(target=target, status="SCORED", scored=True, results=results,
                primary=current.PRIMARY, research_only=True, production_promotion=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("commit", "grade"))
    parser.add_argument("--folder", required=True, type=Path)
    parser.add_argument("--previous-record", type=Path)
    args = parser.parse_args()
    if args.mode == "commit":
        print(commit(args.folder, args.previous_record))
        return
    rows, sha = current.previous.source()
    out = Path("loto7_agent_output")
    issued = active_prediction_rows(out/"predictions.csv", out/"prediction_corrections.csv")
    results = []
    for path in sorted(args.folder.glob("upper_*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        if path.name != f"upper_{record['target']}.json":
            raise ValueError("target/filename mismatch")
        results.append(grade(record, rows, issued))
    if not results or current.previous.source()[1] != sha:
        raise ValueError("no stored comparisons or source changed")
    print(json.dumps(results, ensure_ascii=False, allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
