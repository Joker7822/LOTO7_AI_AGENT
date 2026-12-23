"""Prospective research commitments. Never publish numbers or write to the production ledger."""
import argparse
from datetime import date, datetime
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from audit_ledger import active_prediction_rows
from research import dual_anchor_forward as previous
from research import third_ticket_replay as study

prior = previous.prior
FILES = ("research/third_ticket_replay.py", "research/third_ticket_forward.py")
SOURCE = Path("loto7_agent_output/source_validation.json")


def protocol():
    return dict(version=study.VERSION, primary=study.PRIMARY, reference=study.REFERENCE,
                arms=list(study.ARMS), objectives=list(study.METRICS), first=study.FIRST, last=study.LAST,
                code={p: sha256(Path(p).read_bytes()).hexdigest() for p in FILES},
                research_only=True, issued=False, production_promotion=False)


def selections(prefix, earlier):
    target = len(prefix)+1
    if target != earlier["target"] or prior.digest(prefix) != earlier["prefix_digest"]:
        raise ValueError("stage 12 prefix differs")
    orders, options = study.old.allocation.forecast(prefix)
    parents = {k: options[study.old.PARENTS[k]]["tickets"] for k in "CS"}
    plans = study.plans(parents, orders["current"])
    for a in study.CONTROLS:
        if prior.digest([study.dual.VERSION, target, a, plans[a]]) != earlier["hashes"][a]:
            raise ValueError("stage 12 control changed")
    hashes = {a: prior.digest([study.VERSION, target, a, p]) for a, p in plans.items()}
    proof = dict(hashes=hashes, prefix_digest=prior.digest(prefix), earlier_digest=prior.digest(earlier))
    return (plans, parents), proof


def commit(folder, earlier_path=None):
    snapshot = SOURCE.read_bytes()
    config = protocol()
    rows, sha = study.SOURCE()
    target = len(rows)+1
    path = folder/f"third_{target}.json"
    if path.exists():
        raise FileExistsError(path)
    report = json.loads(snapshot)
    schedule = report["sources"]["official_schedule"]
    day = date.fromisoformat(schedule["date"])
    checked = datetime.fromisoformat(report["checked_at_jst"])
    if (checked.tzinfo is None or schedule["round"] != target or day <= date.fromisoformat(rows[-1]["抽せん日"])
            or report["verification_provenance"]["draw_csv_sha256"] != sha):
        raise ValueError("invalid schedule or draw source")
    prior.before_cutoff(target, day, datetime.now(prior.JST))
    if earlier_path is None:
        with TemporaryDirectory() as temp:
            earlier = json.loads(previous.commit(Path(temp)).read_text(encoding="utf-8"))
    else:
        earlier = json.loads(earlier_path.read_text(encoding="utf-8"))
    origin = earlier
    while "earlier" in origin:
        origin = origin["earlier"]
    if (earlier["scheduled"] != day.isoformat() or earlier["target"] != target
            or origin["source_sha256"] != sha or origin["prefix_sha256"] != prior.digest(rows)
            or previous.grade(earlier, rows, [])["status"] != "WAIT_FOR_RESULT"):
        raise ValueError("stage 12 registration differs")
    _, proof = selections(rows, earlier)
    if (study.SOURCE()[1] != sha or SOURCE.read_bytes() != snapshot or protocol() != config
            or previous.protocol()["code"] != earlier["code"] or previous.previous.protocol()["code"] != earlier["earlier"]["code"]
            or not previous.previous.earlier_code_matches(earlier["earlier"]["earlier"])):
        raise ValueError("input or program changed")
    stamp = datetime.now(prior.JST)
    prior.before_cutoff(target, day, stamp)
    if stamp < max(checked, datetime.fromisoformat(earlier["recorded_at_jst"])):
        raise ValueError("timestamps out of sequence")
    record = dict(**config, **proof, target=target, scheduled=day.isoformat(),
                  recorded_at_jst=stamp.isoformat(), earlier=earlier)
    folder.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")
    return path


def grade(record, rows, issued):
    n, earlier = record["target"], record["earlier"]
    stamp = datetime.fromisoformat(record["recorded_at_jst"])
    day = date.fromisoformat(record["scheduled"])
    prior.before_cutoff(n, day, stamp)
    if stamp.utcoffset() != prior.JST.utcoffset(None):
        raise ValueError("expected JST timestamp")
    if (any(type(record.get(k)) is not type(v) or record[k] != v for k, v in protocol().items())
            or not study.FIRST <= n <= study.LAST or n != earlier["target"] or len(rows) < n-1
            or earlier["scheduled"] != day.isoformat() or stamp < datetime.fromisoformat(earlier["recorded_at_jst"])
            or record.get("earlier_digest") != prior.digest(earlier)
            or record.get("prefix_digest") != prior.digest(rows[:n-1])):
        raise ValueError("invalid registration or history")
    (layouts, parents), proof = selections(rows[:n-1], earlier)
    if any(record.get(k) != v for k, v in proof.items()):
        raise ValueError("plan hashes differ")
    # Includes the original date, official five-ticket baseline, issuance window and data checks.
    baseline = previous.grade(earlier, rows, issued)
    if not baseline["scored"]:
        if len(rows) >= n or baseline["status"] != "WAIT_FOR_RESULT":
            raise ValueError("unexpected pending status")
        return dict(target=n, status="WAIT_FOR_RESULT", scored=False)
    if len(rows) < n or rows[n-1]["回別"] != f"第{n}回" or rows[n-1]["抽せん日"] != day.isoformat():
        raise ValueError("draw result mismatch")
    scores = study.grade(layouts, rows[n-1], parents)
    for a in study.CONTROLS:
        expected = baseline["results"][a]
        if any(scores[a][k] != v for k, v in expected.items()
               if k not in ("changed", "new_pool", "edit_squares", "reselected")):
            raise ValueError("control scoring changed")
    return dict(target=n, status="SCORED", scored=True, results=scores)


def progress(records, rows, issued):
    targets = [r["target"] for r in records]
    if not targets or len(set(targets)) != len(targets):
        raise ValueError("missing or duplicate registrations")
    results = [grade(r, rows, issued) for r in sorted(records, key=lambda x: x["target"])]
    done = [r["results"] for r in results if r["scored"]]
    planned = range(study.FIRST, study.LAST+1)
    return dict(planned=len(planned), primary=study.PRIMARY, reference=study.REFERENCE,
                registered=len(targets), scored=len(done), complete=len(done) == len(planned),
                pending=[r["target"] for r in results if not r["scored"]],
                missed=[n for n in planned if n <= len(rows) and n not in targets],
                unregistered_future=[n for n in planned if n > len(rows) and n not in targets],
                research_only=True, production_promotion=False,
                totals=study.summary(done) if done else None, results=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("commit", "grade"))
    parser.add_argument("--folder", required=True, type=Path)
    parser.add_argument("--previous-record", type=Path)
    args = parser.parse_args()
    if args.mode == "commit":
        print(commit(args.folder, args.previous_record))
        return
    rows, sha = study.SOURCE()
    folder = Path("loto7_agent_output")
    issued = active_prediction_rows(folder/"predictions.csv", folder/"prediction_corrections.csv")
    records = []
    for path in sorted(args.folder.glob("third_*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        if path.name != f"third_{record['target']}.json":
            raise ValueError("registration filename mismatch")
        records.append(record)
    state = progress(records, rows, issued)
    if study.SOURCE()[1] != sha:
        raise ValueError("input changed")
    print(json.dumps(state, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
