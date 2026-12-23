"""Single-draw research audit of the stage 21 calendars at round 709."""
import argparse
from datetime import date, datetime
from hashlib import sha256
import json
from pathlib import Path

from audit_ledger import active_prediction_rows
from research import block_choice_forward as previous
from research import block_offset_replay as study

prior = previous.prior
TARGET = study.NEXT
FILES = ("research/block_offset_replay.py", "research/block_offset_forward.py",
         "research/block_offset_protocol.json")
SOURCE = previous.SOURCE


def protocol():
    spec = study.protocol()
    return dict(version=study.VERSION, target=TARGET, parent_sha256=spec["parent_record_709_sha256"],
                code={p: sha256(Path(p).read_bytes()).hexdigest() for p in FILES},
                research_only=True, issued=False, production_promotion=False)


def choices(history, parent):
    """Every offset uses the last selection already due on the date of round 709."""
    starts = [study.anchor(j, TARGET) for j in study.OFFSETS]
    plans = study.plans_for(history, starts)
    hashes = parent["earlier"]["hashes"]
    if parent["target"] != TARGET or set(hashes) != set(study.prior.previous.ARMS):
        raise ValueError("invalid stage 19 or 20 record")
    decisions = []
    for j, n in enumerate(starts):
        for arm in study.ARMS:
            rule, q = arm.split("_")
            method = study.applied(plans[n,q], rule, TARGET)
            if not j and method != parent["methods"][arm]:
                raise ValueError("offset zero drift")
            binding = prior.digest([study.VERSION, TARGET, j, arm, n, method, hashes[method]])
            decisions.append(dict(offset=j, arm=arm, start=n, method=method, binding=binding))
    return decisions


def check_parent(parent, history):
    raw = (json.dumps(parent, ensure_ascii=False, indent=2, allow_nan=False)+"\n").encode()
    if sha256(raw).hexdigest() != protocol()["parent_sha256"]:
        raise ValueError("stage 20 record mismatch")
    config = previous.protocol() | previous.proof(study.prior.lock(history[-study.BLOCK:]), parent["earlier"])
    if any(prior.digest(parent.get(k)) != prior.digest(v) for k, v in config.items()):
        raise ValueError("stage 20 lock mismatch")


def commit(folder, stage19, path):
    config = protocol()
    output = folder/f"block_offset_{TARGET}.json"
    if output.exists():
        raise FileExistsError(output)
    snapshot = SOURCE.read_bytes()
    rows, sha = study.prior.previous.SOURCE()
    if len(rows) != TARGET-1:
        raise ValueError("registration is limited to the first prospective draw")
    study.prior.history_check(rows)
    source = json.loads(snapshot)
    day = date.fromisoformat(source["sources"]["official_schedule"]["date"])
    verified = datetime.fromisoformat(source["checked_at_jst"])
    prior.before_cutoff(TARGET, day, datetime.now(prior.JST))
    raw = path.read_bytes()
    parent = json.loads(raw)
    history = study.prior.load(stage19)
    check_parent(parent, history)
    if (source["status"] != "ok" or source["latest"]["round"] != TARGET-1 or verified.tzinfo is None
            or source["verification_provenance"]["draw_csv_sha256"] != sha
            or source["sources"]["official_schedule"]["round"] != TARGET
            or parent["scheduled"] != day.isoformat() or parent["prefix_digest"] != prior.digest(rows)
            or previous.grade(parent, rows, [], study.prior.lock(history[-study.BLOCK:]))["status"] != "WAIT_FOR_RESULT"):
        raise ValueError("source or prior verification failed")
    decisions = choices(history, parent)
    if (SOURCE.read_bytes() != snapshot or study.prior.previous.SOURCE()[1] != sha
            or config != protocol() or path.read_bytes() != raw):
        raise ValueError("registration inputs changed")
    stamp = datetime.now(prior.JST)
    prior.before_cutoff(TARGET, day, stamp)
    if stamp < max(verified, datetime.fromisoformat(parent["recorded_at_jst"])):
        raise ValueError("timestamp order")
    record = dict(**config, recorded_at_jst=stamp.isoformat(), scheduled=day.isoformat(),
                  choices=decisions, earlier=parent)
    folder.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")
    return output


def grade(record, rows, issued, history):
    study.prior.history_check(rows)
    parent = record["earlier"]
    check_parent(parent, history)
    stamp = datetime.fromisoformat(record["recorded_at_jst"])
    day = date.fromisoformat(parent["scheduled"])
    prior.before_cutoff(TARGET, day, stamp)
    if (stamp.utcoffset() != prior.JST.utcoffset(None) or stamp < datetime.fromisoformat(parent["recorded_at_jst"])
            or record["scheduled"] != parent["scheduled"] or parent["prefix_digest"] != prior.digest(rows[:TARGET-1])
            or any(prior.digest(record.get(k)) != prior.digest(v) for k, v in protocol().items())
            or prior.digest(record["choices"]) != prior.digest(choices(history, parent))):
        raise ValueError("invalid registration or selection")
    # The pinned stage 20 proof links each method to this same verified stage 19 record.
    # Stage 19 has all 14 candidate scores per ratio, whereas stage 20 retains a subset.
    baseline = previous.previous.grade(parent["earlier"], rows, issued)
    status = dict(target=TARGET, registered=1, schedules=len(record["choices"]), research_only=True,
                  production_promotion=False, issued=False)
    if not baseline["scored"]:
        if len(rows) >= TARGET or baseline["status"] != "WAIT_FOR_RESULT":
            raise ValueError("unexpected pending status")
        return dict(**status, status="WAIT_FOR_RESULT", scored=0)
    if (len(rows) < TARGET or rows[TARGET-1]["回別"] != f"第{TARGET}回"
            or rows[TARGET-1]["抽せん日"] != day.isoformat()):
        raise ValueError("draw result mismatch")
    scored = []
    for d in record["choices"]:
        result = baseline["results"][d["method"]]
        scored.append(dict(offset=d["offset"], arm=d["arm"], method=d["method"],
                           **{m: result[m] for m in study.METRICS}))
    return dict(**status, status="SCORED", scored=1, results=scored)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("commit", "grade"))
    parser.add_argument("--stage19", type=Path, required=True)
    parser.add_argument("--folder", type=Path, required=True)
    parser.add_argument("--previous-record", type=Path)
    args = parser.parse_args()
    if (args.mode == "commit") != bool(args.previous_record):
        parser.error("--previous-record is required only for commit")
    if args.mode == "commit":
        print(commit(args.folder, args.stage19, args.previous_record))
        return
    source = Path("loto7_agent_output")
    rows, sha = study.prior.previous.SOURCE()
    issued = active_prediction_rows(source/"predictions.csv", source/"prediction_corrections.csv")
    record = json.loads((args.folder/f"block_offset_{TARGET}.json").read_bytes())
    result = grade(record, rows, issued, study.prior.load(args.stage19))
    if study.prior.previous.SOURCE()[1] != sha:
        raise ValueError("source changed")
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
