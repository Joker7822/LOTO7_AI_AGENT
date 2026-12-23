"""Bind the matched frozen controls to existing round 709 research records."""
import argparse
from datetime import date, datetime
from hashlib import sha256
import json
from pathlib import Path

from audit_ledger import active_prediction_rows
from research import block_choice_replay as base
from research import block_freeze_replay as study
from research import block_offset_forward as previous
from research import direct_pair_forward as direct
from research.seat_swap_forward import JST, before_cutoff, digest

TARGET = previous.TARGET
FILES = ("research/block_freeze_replay.py", "research/block_freeze_forward.py",
         "research/block_freeze_protocol.json")


def protocol():
    spec = study.protocol()
    return dict(version=study.VERSION, target=TARGET, parent_sha256=spec["parent_record_709_sha256"],
                code={k: sha256(Path(k).read_bytes()).hexdigest() for k in FILES},
                research_only=True, issued=False, production_promotion=False)


def links(history, parent):
    """Use the initial method's *round 709* hash, never its initial ticket numbers."""
    raw = (json.dumps(parent, ensure_ascii=False, indent=2, allow_nan=False)+"\n").encode()
    if sha256(raw).hexdigest() != protocol()["parent_sha256"]:
        raise ValueError("unexpected stage 21 record")
    starts = [study.FIRST+j for j in study.OFFSETS]
    initial = study.prior.plans_for(history, starts)
    hashes = parent["earlier"]["earlier"]["hashes"]
    pairs = []
    for j in study.OFFSETS:
        for arm in study.ARMS:
            rule, q = arm.split("_")
            n = starts[j]
            method = study.prior.applied(initial[n,q], rule, n)
            item = parent["choices"][len(pairs)]
            if item["offset"] != j or item["arm"] != arm:
                raise ValueError("wrong stage 21 calendar")
            binding = digest([study.VERSION, TARGET, j, arm, item["binding"], n, method, hashes[method]])
            pairs.append(dict(offset=j, arm=arm, start=n, frozen=method, rolling=item["method"], binding=binding))
    if len(pairs) != len(parent["choices"]):
        raise ValueError("unexpected calendar count")
    return pairs


def commit(folder, stage19, previous_path):
    output = folder/f"block_freeze_{TARGET}.json"
    if output.exists():
        raise FileExistsError(output)
    config = protocol()
    snapshot = previous.SOURCE.read_bytes()
    source = json.loads(snapshot)
    rows, checksum = study.SOURCE()
    base.history_check(rows)
    raw = previous_path.read_bytes()
    parent = json.loads(raw)
    day = date.fromisoformat(parent["scheduled"])
    checked = datetime.fromisoformat(source["checked_at_jst"])
    if (len(rows) != TARGET-1 or source["status"] != "ok" or checked.tzinfo is None
            or source["latest"]["round"] != TARGET-1 or source["verification_provenance"]["draw_csv_sha256"] != checksum
            or source["sources"]["official_schedule"] != {"round": TARGET, "date": day.isoformat()}):
        raise ValueError("invalid source or schedule")
    before_cutoff(TARGET, day, datetime.now(JST))
    history = base.load(stage19)
    pairs = links(history, parent)
    if previous.grade(parent, rows, [], history)["status"] != "WAIT_FOR_RESULT":
        raise ValueError("unexpected earlier status")
    if (previous.SOURCE.read_bytes() != snapshot or previous_path.read_bytes() != raw
            or study.SOURCE()[1] != checksum or config != protocol()):
        raise ValueError("registration inputs changed")
    stamp = datetime.now(JST)
    before_cutoff(TARGET, day, stamp)
    if stamp < max(checked, datetime.fromisoformat(parent["recorded_at_jst"])):
        raise ValueError("timestamp order")
    record = dict(**config, recorded_at_jst=stamp.isoformat(), scheduled=day.isoformat(),
                  pairs=pairs, earlier=parent)
    folder.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")
    return output


def grade(record, rows, issued, history):
    parent = record["earlier"]
    stamp = datetime.fromisoformat(record["recorded_at_jst"])
    day = date.fromisoformat(parent["scheduled"])
    before_cutoff(TARGET, day, stamp)
    if (stamp.utcoffset() != JST.utcoffset(None) or stamp < datetime.fromisoformat(parent["recorded_at_jst"])
            or record["scheduled"] != day.isoformat()
            or any(digest(record.get(k)) != digest(v) for k, v in protocol().items())
            or digest(record["pairs"]) != digest(links(history, parent))):
        raise ValueError("invalid registration or frozen pairs")
    # The preceding audit checks the full chain including the actual issuance ledger.
    original = previous.grade(parent, rows, issued, history)
    status = dict(target=TARGET, registered=1, pairs=len(record["pairs"]), research_only=True,
                  production_promotion=False, issued=False)
    if not original["scored"]:
        if len(rows) != TARGET-1 or original["status"] != "WAIT_FOR_RESULT":
            raise ValueError("unexpected pending status")
        return dict(**status, status="WAIT_FOR_RESULT", scored=0)
    if (len(rows) < TARGET or rows[TARGET-1]["回別"] != f"第{TARGET}回"
            or rows[TARGET-1]["抽せん日"] != day.isoformat()):
        raise ValueError("draw result mismatch")
    # Stage 21 returns only the rolling scores. Resolve every frozen method from stage 19.
    earlier = parent["earlier"]["earlier"]
    layouts, proof = direct.selections(rows[:TARGET-1], earlier["earlier"])
    if any(earlier[k] != v for k, v in proof.items()):
        raise ValueError("stage 19 binding mismatch")
    scores = direct.study.grade(layouts, rows[TARGET-1])
    results = []
    for p, r in zip(record["pairs"], original["results"], strict=True):
        if (r["arm"], r["offset"], r["method"]) != (p["arm"], p["offset"], p["rolling"]):
            raise ValueError("unmatched score")
        a, b = scores[p["frozen"]], scores[p["rolling"]]
        if any(b[k] != r[k] for k in study.METRICS):
            raise ValueError("stage 21 score mismatch")
        results.append(dict(arm=p["arm"], offset=p["offset"], frozen=p["frozen"], rolling=p["rolling"],
                            metrics={k: dict(frozen=a[k], rolling=b[k],
                                             delta=None if None in (a[k], b[k]) else b[k]-a[k])
                                     for k in study.METRICS}))
    return dict(**status, status="SCORED", scored=1, results=results)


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
    folder = Path("loto7_agent_output")
    rows, sha = study.SOURCE()
    issued = active_prediction_rows(folder/"predictions.csv", folder/"prediction_corrections.csv")
    record = json.loads((args.folder/f"block_freeze_{TARGET}.json").read_bytes())
    result = grade(record, rows, issued, base.load(args.stage19))
    if study.SOURCE()[1] != sha:
        raise ValueError("draw source changed")
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
