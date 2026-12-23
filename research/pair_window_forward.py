"""Stage 16 research-only commitments. No prospective tickets or official ledger writes."""
import argparse
from datetime import date, datetime
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from audit_ledger import active_prediction_rows
from research import pair_window_replay as study
from research import repartition_forward as previous

prior = previous.prior
FILES = ("research/pair_window_replay.py", "research/pair_window_forward.py", "research/pair_window_protocol.json")
SOURCE = previous.SOURCE


def protocol():
    study.protocol()
    return dict(version=study.VERSION, primary=study.PRIMARY, reference=study.REFERENCE,
                arms=list(study.ARMS), objectives=list(study.METRICS), first=study.FIRST, last=study.LAST,
                code={p: sha256(Path(p).read_bytes()).hexdigest() for p in FILES},
                research_only=True, issued=False, production_promotion=False)


def selections(prefix, earlier):
    target = len(prefix)+1
    digest = prior.digest(prefix)
    if target != earlier["target"] or digest != earlier["prefix_digest"]:
        raise ValueError("stage 15 prefix mismatch")
    orders, options = study.old.allocation.forecast(prefix)
    parents = {k: options[study.old.PARENTS[k]]["tickets"] for k in "CS"}
    layouts, _, _ = study.plans(parents, orders["current"], prefix)
    for arm,old_arm in study.CONTROLS.items():
        if prior.digest([study.prior.VERSION, target, old_arm, layouts[arm]]) != earlier["hashes"][old_arm]:
            raise ValueError("stage 15 control changed")
    hashes = {a:prior.digest([study.VERSION, target, a, p]) for a,p in layouts.items()}
    proof = dict(hashes=hashes, prefix_digest=digest, earlier_digest=prior.digest(earlier))
    return (layouts, parents), proof


def matches_earlier_code(record):
    # Stages 15 through 12 precede stage 11's recursive verifier.
    layer = previous
    for _ in range(4):
        if layer.protocol()["code"] != record["code"]:
            return False
        layer,record = layer.previous,record["earlier"]
    return layer.protocol()["code"] == record["code"] and layer.earlier_code_matches(record["earlier"])


def commit(folder, earlier_path=None):
    config = protocol()
    snapshot = SOURCE.read_bytes()
    rows, sha = study.SOURCE()
    target = len(rows)+1
    path = folder/f"pair_window_{target}.json"
    if path.exists():
        raise FileExistsError(path)
    report = json.loads(snapshot)
    schedule = report["sources"]["official_schedule"]
    day = date.fromisoformat(schedule["date"])
    checked = datetime.fromisoformat(report["checked_at_jst"])
    if (report["status"] != "ok" or checked.tzinfo is None or report["latest"]["round"] != target-1
            or schedule["round"] != target or day <= date.fromisoformat(rows[-1]["抽せん日"])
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
        raise ValueError("stage 15 registration mismatch")
    _, proof = selections(rows, earlier)
    if (study.SOURCE()[1] != sha or SOURCE.read_bytes() != snapshot or protocol() != config
            or not matches_earlier_code(earlier)):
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
    if (stamp.utcoffset() != prior.JST.utcoffset(None)
            or any(type(record.get(k)) is not type(v) or record[k] != v for k,v in protocol().items())
            or not study.FIRST <= n <= study.LAST or n != earlier["target"] or len(rows) < n-1
            or earlier["scheduled"] != day.isoformat() or stamp < datetime.fromisoformat(earlier["recorded_at_jst"])
            or record.get("earlier_digest") != prior.digest(earlier)
            or record.get("prefix_digest") != prior.digest(rows[:n-1])):
        raise ValueError("invalid registration or history")
    (layouts, parents), proof = selections(rows[:n-1], earlier)
    if any(record.get(k) != v for k,v in proof.items()):
        raise ValueError("plan hashes differ")
    # Delegate official issuance, earlier commitment and history checks to the full chain.
    baseline = previous.grade(earlier, rows, issued)
    if not baseline["scored"]:
        if len(rows) >= n or baseline["status"] != "WAIT_FOR_RESULT":
            raise ValueError("unexpected pending status")
        return dict(target=n, status="WAIT_FOR_RESULT", scored=False)
    if len(rows) < n or rows[n-1]["回別"] != f"第{n}回" or rows[n-1]["抽せん日"] != day.isoformat():
        raise ValueError("draw result mismatch")
    scores = study.grade(layouts, rows[n-1], parents)
    for a,old_arm in study.CONTROLS.items():
        expected = baseline["results"][old_arm]
        if expected != scores[a]:
            raise ValueError("control scoring changed")
    return dict(target=n, status="SCORED", scored=True, results=scores)


def progress(records, rows, issued):
    targets = [r["target"] for r in records]
    if not targets or len(set(targets)) != len(targets):
        raise ValueError("missing or duplicate registrations")
    results = [grade(r, rows, issued) for r in sorted(records, key=lambda x:x["target"])]
    done = [{a:dict(v,draw=r["target"]) for a,v in r["results"].items()}
            for r in results if r["scored"]]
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
    src = Path("loto7_agent_output")
    issued = active_prediction_rows(src/"predictions.csv", src/"prediction_corrections.csv")
    records = []
    for path in sorted(args.folder.glob("pair_window_*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        if path.name != f"pair_window_{record['target']}.json":
            raise ValueError("registration filename mismatch")
        records.append(record)
    state = progress(records, rows, issued)
    if study.SOURCE()[1] != sha:
        raise ValueError("input changed")
    print(json.dumps(state, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
