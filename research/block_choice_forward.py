"""Research-only block choices bound to a verified stage 19 registration. No issuance."""
import argparse
from datetime import date, datetime
from hashlib import sha256
import json
from pathlib import Path

from audit_ledger import active_prediction_rows
from research import block_choice_replay as study
from research import direct_pair_forward as previous

prior = previous.prior
FILES = ("research/block_choice_replay.py", "research/block_choice_forward.py",
         "research/block_choice_protocol.json")
SOURCE = previous.SOURCE


def protocol():
    spec = study.protocol()
    return dict(version=study.VERSION, primary=study.PRIMARY, reference=study.REFERENCE,
                first=study.FIRST, last=study.LAST, arms=list(study.ARMS), block=spec["next_lock"],
                history_digest=spec["history_digest"], input_sha256=spec["input_sha256"],
                code={p: sha256(Path(p).read_bytes()).hexdigest() for p in FILES},
                research_only=True, issued=False, production_promotion=False)


def proof(choices, earlier):
    """Link to actual pre-draw hashes, without exposing a new set of future numbers."""
    n = earlier["target"]
    if type(n) is not int or not study.FIRST <= n <= study.LAST:
        raise ValueError("outside forward period")
    if set(earlier["hashes"]) != set(study.previous.ARMS):
        raise ValueError("missing stage 19 hashes")
    methods, hashes = {}, {}
    for q in study.RATIOS:
        p = choices[q]
        if (p["ratio"] != q or p["start"] != study.FIRST or p["end"] != study.FIRST+study.BLOCK-1
                or p["train_start"] != study.FIRST-study.BLOCK or p["train_end"] != study.FIRST-1):
            raise ValueError("wrong choice block")
        for rule in study.RULES:
            a = rule+"_"+q
            method = p[rule]
            if method not in study.candidates(q):
                raise ValueError("wrong candidate")
            methods[a] = method
            hashes[a] = prior.digest([study.VERSION, n, a, method, earlier["hashes"][method]])
    return dict(methods=methods, hashes=hashes, choice_digest=prior.digest(choices),
                prefix_digest=earlier["prefix_digest"], earlier_digest=prior.digest(earlier))


def locked(stage19):
    return study.lock(study.load(stage19)[-study.BLOCK:])


def commit(folder, stage19, earlier_path):
    config = protocol()
    snapshot = SOURCE.read_bytes()
    rows, sha = study.previous.SOURCE()
    study.history_check(rows)
    n = len(rows)+1
    if not study.FIRST <= n <= study.LAST:
        raise ValueError("outside forward period")
    path = folder/f"block_choice_{n}.json"
    if path.exists():
        raise FileExistsError(path)
    report = json.loads(snapshot)
    schedule = report["sources"]["official_schedule"]
    day = date.fromisoformat(schedule["date"])
    checked = datetime.fromisoformat(report["checked_at_jst"])
    if (report["status"] != "ok" or checked.tzinfo is None or report["latest"]["round"] != n-1
            or schedule["round"] != n or day <= date.fromisoformat(rows[-1]["抽せん日"])
            or report["verification_provenance"]["draw_csv_sha256"] != sha):
        raise ValueError("invalid schedule or draw source")
    prior.before_cutoff(n, day, datetime.now(prior.JST))
    raw = earlier_path.read_bytes()
    earlier = json.loads(raw)
    origin = earlier
    while "earlier" in origin:
        origin = origin["earlier"]
    if (earlier["target"] != n or earlier["scheduled"] != day.isoformat()
            or origin["source_sha256"] != sha or earlier["prefix_digest"] != prior.digest(rows)
            or previous.grade(earlier, rows, [])["status"] != "WAIT_FOR_RESULT"):
        raise ValueError("stage 19 registration mismatch")
    link = proof(locked(stage19), earlier)
    if (study.previous.SOURCE()[1] != sha or SOURCE.read_bytes() != snapshot or protocol() != config
            or earlier_path.read_bytes() != raw or earlier["code"] != previous.protocol()["code"]
            or not previous.matches_earlier_code(earlier["earlier"])):
        raise ValueError("input or code changed")
    stamp = datetime.now(prior.JST)
    prior.before_cutoff(n, day, stamp)
    if stamp < max(checked, datetime.fromisoformat(earlier["recorded_at_jst"])):
        raise ValueError("timestamp order")
    record = dict(**config, **link, target=n, scheduled=day.isoformat(),
                  recorded_at_jst=stamp.isoformat(), earlier=earlier)
    folder.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")
    return path


def grade(record, rows, issued, choices):
    study.history_check(rows)
    n, earlier = record["target"], record["earlier"]
    stamp = datetime.fromisoformat(record["recorded_at_jst"])
    day = date.fromisoformat(record["scheduled"])
    if type(n) is not int or stamp.utcoffset() != prior.JST.utcoffset(None):
        raise ValueError("invalid target or timestamp")
    prior.before_cutoff(n, day, stamp)
    expected = protocol() | proof(choices, earlier)
    if (n != earlier["target"] or earlier["scheduled"] != day.isoformat()
            or len(rows) < n-1 or stamp < datetime.fromisoformat(earlier["recorded_at_jst"])
            or record["prefix_digest"] != prior.digest(rows[:n-1])
            or any(prior.digest(record.get(k)) != prior.digest(v) for k,v in expected.items())):
        raise ValueError("invalid registration or choice")
    baseline = previous.grade(earlier, rows, issued)
    if not baseline["scored"]:
        if len(rows) >= n or baseline["status"] != "WAIT_FOR_RESULT":
            raise ValueError("unexpected pending status")
        return dict(target=n, status="WAIT_FOR_RESULT", scored=False)
    if len(rows) < n or rows[n-1]["回別"] != f"第{n}回" or rows[n-1]["抽せん日"] != day.isoformat():
        raise ValueError("draw result mismatch")
    data = baseline["results"]
    results = {a: dict(data[a], draw=n) for q in study.RATIOS for a in study.references(q).values()}
    for a, method in expected["methods"].items():
        results[a] = dict(data[method], method=method, draw=n)
    return dict(target=n, status="SCORED", scored=True, results=results)


def progress(records, rows, issued, stage19):
    targets = [r["target"] for r in records]
    if not targets or any(type(n) is not int for n in targets) or len(set(targets)) != len(targets):
        raise ValueError("missing or duplicate registrations")
    choices = locked(stage19)
    results = [grade(r, rows, issued, choices) for r in sorted(records, key=lambda x:x["target"])]
    done = [r["results"] for r in results if r["scored"]]
    planned = range(study.FIRST, study.LAST+1)
    return dict(planned=len(planned), primary=study.PRIMARY, reference=study.REFERENCE,
                registered=len(targets), scored=len(done), complete=len(done) == len(planned),
                pending=[r["target"] for r in results if not r["scored"]],
                missed=[n for n in planned if n <= len(rows) and n not in targets],
                unregistered_future=[n for n in planned if n > len(rows) and n not in targets],
                research_only=True, production_promotion=False,
                totals=study.compare_rows(done) if done else None, results=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("commit", "grade"))
    parser.add_argument("--stage19", required=True, type=Path)
    parser.add_argument("--folder", required=True, type=Path)
    parser.add_argument("--previous-record", type=Path)
    args = parser.parse_args()
    if (args.mode == "commit") != bool(args.previous_record):
        parser.error("--previous-record is required only for commit")
    if args.mode == "commit":
        print(commit(args.folder, args.stage19, args.previous_record))
        return
    rows, sha = study.previous.SOURCE()
    src = Path("loto7_agent_output")
    issued = active_prediction_rows(src/"predictions.csv", src/"prediction_corrections.csv")
    records = []
    for path in sorted(args.folder.glob("block_choice_*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        if path.name != f"block_choice_{record['target']}.json":
            raise ValueError("registration filename mismatch")
        records.append(record)
    state = progress(records, rows, issued, args.stage19)
    if study.previous.SOURCE()[1] != sha:
        raise ValueError("input changed")
    print(json.dumps(state, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
