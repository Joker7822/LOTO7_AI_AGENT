"""Local research commitments for rounds 709..734. Never emit tickets or alter the ledger."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from audit_ledger import active_prediction_rows
from production_pair_ridge import next_pair
from production_roi_cash35_v2 import training_arrays_from_canonical_rows
from research import upper_grade_forward as previous
from research import role_mix_replay as model

prior = previous.prior
FILES = ("research/role_mix_forward.py", "research/role_mix_replay.py")
FIELDS = ("any_prize", "main_ge4", "main_ge5", "six_only", "miss_three", "reference_yen")


def identity():
    return {p: hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in FILES}


def protocol():
    return dict(version=model.VERSION, primary=model.PRIMARY, reference="fixed",
                first=model.FIRST, last=model.LAST, research_only=True, issued=False,
                production_promotion=False, code=identity())


def selections(rows, earlier):
    target = len(rows)+1
    base = earlier["earlier"]
    if (target != earlier["target"] or target != base["target"]
            or prior.digest(rows) != base["prefix_sha256"]):
        raise ValueError("prefix or target mismatch")
    arrays = training_arrays_from_canonical_rows(rows)
    pair = next_pair(*arrays[:2])[2]
    layouts = model.decide(rows, *arrays, pair)
    hashes = {}
    for name, (tickets, moves) in layouts.items():
        if name in ("fixed", "swap1", "swap2"):
            if prior.digest([prior.study.VERSION, target, name, tickets]) != base["hashes"][name]:
                raise ValueError("prior seat layout differs")
        if name in ("fixed", "swap2"):
            old = prior.digest([previous.current.VERSION, target, name, tickets, moves])
            if old != earlier["hashes"][name]:
                raise ValueError("upper study baseline differs")
        hashes[name] = prior.digest([model.VERSION, target, name, tickets, moves])
    return layouts, hashes


def commit(folder, earlier_path=None):
    rows, sha = model.old.source()
    target = len(rows)+1
    dest = folder/f"mix_{target}.json"
    if dest.exists():
        raise FileExistsError(dest)
    source = Path("loto7_agent_output/source_validation.json")
    raw = source.read_bytes()
    snapshot = json.loads(raw)
    schedule = snapshot["sources"]["official_schedule"]
    day = datetime.fromisoformat(schedule["date"]).date()
    if (schedule["round"] != target or day <= datetime.fromisoformat(rows[-1]["抽せん日"]).date()
            or snapshot["verification_provenance"]["draw_csv_sha256"] != sha):
        raise ValueError("invalid next draw")
    prior.before_cutoff(target, day, datetime.now(prior.JST))
    files = protocol()
    if earlier_path is None:
        with TemporaryDirectory() as temp:
            earlier = json.loads(previous.commit(Path(temp)).read_text(encoding="utf-8"))
    else:
        earlier = json.loads(earlier_path.read_text(encoding="utf-8"))
    base = earlier["earlier"]
    if (base["scheduled"] != schedule["date"] or base["source_sha256"] != sha
            or previous.grade(earlier, rows, [])["status"] != "WAIT_FOR_RESULT"):
        raise ValueError("earlier registration differs")
    _, proof = previous.commitment(rows, base)
    if any(v != earlier[k] for k, v in proof.items()):
        raise ValueError("earlier hash mismatch")
    _, hashes = selections(rows, earlier)
    if (model.old.source()[1] != sha or raw != source.read_bytes() or files != protocol()
            or previous.identity() != earlier["code"] or prior.code_identity() != base["code_sha256"]):
        raise ValueError("source or algorithm changed")
    now = datetime.now(prior.JST)
    prior.before_cutoff(target, day, now)
    if (now < datetime.fromisoformat(earlier["recorded_at_jst"])
            or now < datetime.fromisoformat(snapshot["checked_at_jst"])):
        raise ValueError("invalid commitment time")
    record = dict(**files, target=target, scheduled=day.isoformat(), recorded_at_jst=now.isoformat(),
                  earlier=earlier, hashes=hashes)
    folder.mkdir(parents=True, exist_ok=True)
    with dest.open("x", encoding="utf-8") as out:
        json.dump(record, out, ensure_ascii=False, allow_nan=False, indent=2)
    return dest


def grade(record, rows, issued):
    target = record["target"]
    earlier = record["earlier"]
    stamp = datetime.fromisoformat(record["recorded_at_jst"])
    prior.before_cutoff(target, datetime.fromisoformat(record["scheduled"]).date(), stamp)
    if (any(type(v) != type(record.get(k)) or record[k] != v for k, v in protocol().items())
            or earlier["target"] != target or not model.FIRST <= target <= model.LAST
            or earlier["earlier"]["scheduled"] != record["scheduled"]
            or datetime.fromisoformat(earlier["recorded_at_jst"]) > stamp
            or len(rows) < target-1):
        raise ValueError("invalid protocol or history")
    former = previous.grade(earlier, rows, issued)
    layouts, hashes = selections(rows[:target-1], earlier)
    if record.get("hashes") != hashes:
        raise ValueError("mix hashes differ")
    if not former["scored"]:
        return former
    scores = {a: model.grade(group, rows[target-1]) for a, (group, _) in layouts.items()}
    for name in ("fixed", "swap2"):
        if any(scores[name][k] != v for k, v in former["results"][name].items()):
            raise ValueError("earlier results differ")
    return dict(target=target, scored=True, status="SCORED", results=scores)


def progress(records, rows, issued):
    targets = [record["target"] for record in records]
    if len(targets) != len(set(targets)):
        raise ValueError("duplicate comparison")
    results = [grade(r, rows, issued) for r in sorted(records, key=lambda r: r["target"])]
    done = [r for r in results if r["scored"]]
    planned = list(range(model.FIRST, model.LAST+1))
    totals = None
    if done:
        totals = {a: {k: sum(r["results"][a][k] for r in done) for k in FIELDS}
                  for a in model.ARMS}
        for a in model.ARMS:
            pairs = [(r["results"][a], r["results"]["fixed"]) for r in done]
            totals[a].update(gained=sum(x["any_prize"] > y["any_prize"] for x,y in pairs),
                             lost=sum(x["any_prize"] < y["any_prize"] for x,y in pairs))
    return dict(planned=len(planned), primary=model.PRIMARY, registered=len(records), scored=len(done),
                complete=len(done) == len(planned), pending=[r["target"] for r in results if not r["scored"]],
                missed=[n for n in planned if n <= len(rows) and n not in targets],
                unregistered_future=[n for n in planned if n > len(rows) and n not in targets],
                research_only=True, production_promotion=False, totals=totals, results=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("commit", "grade"))
    parser.add_argument("--folder", required=True, type=Path)
    parser.add_argument("--previous-record", type=Path)
    args = parser.parse_args()
    if args.mode == "commit":
        print(commit(args.folder, args.previous_record))
        return
    rows, sha = model.old.source()
    out = Path("loto7_agent_output")
    issued = active_prediction_rows(out/"predictions.csv", out/"prediction_corrections.csv")
    records = []
    for p in sorted(args.folder.glob("mix_*.json")):
        record = json.loads(p.read_text(encoding="utf-8"))
        if p.name != f"mix_{record['target']}.json":
            raise ValueError("invalid record name")
        records.append(record)
    if not records:
        raise ValueError("no research records")
    summary = progress(records, rows, issued)
    if model.old.source()[1] != sha:
        raise ValueError("source changed during grading")
    print(json.dumps(summary, indent=2, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
