"""Independent research-only recovery; never modifies legacy ledgers."""
import hashlib
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
import accuracy_extension_agent as candidate
import continuous_learning_agent as ledger
from joint_set_v2_signal_oos_guard import validate_trusted_source

JST = timezone(timedelta(hours=9))
FIRST = 707
# Original successful pre-draw run 48184107804, artifact 16227909138.
INITIAL_SHA = "17209b874d56d3758d7a2393372144f5613d5bfe2f807b0917bcee835ad3ad1c"
def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()

def prepare(root, now, previous_sha="0"*64):
    x, _, latest = ledger.validated_draws(root / "loto7.csv")
    source = root / "loto7_agent_output/source_validation.json"
    check = validate_trusted_source(root / "loto7.csv", source)
    schedule = json.loads(source.read_text())["sources"]["official_schedule"]
    target = latest + 1
    if not check["trusted"] or check["round"] != latest or target < FIRST or schedule["round"] != target:
        raise ValueError("untrusted or missing next schedule")
    deadline = datetime.fromisoformat(schedule["date"] + "T00:00:00+09:00")
    if now.tzinfo is None or now >= deadline:
        raise ValueError("freeze deadline passed")
    _, _, prediction = candidate.walk(x, last_n=1)
    from research.prospective_recovery_v2 import seal
    vector = [float(v) for v in prediction["inclusion_p_canonical"]]
    manifest = candidate.manifest(root)
    sealed = seal(target, latest, deadline.date(), now, vector, digest(manifest), hashlib.sha256(x.tobytes()).hexdigest(), previous_sha)
    record = {"version": "science-recovery-v2", "target_round": target,
              "frozen_at_jst": now.astimezone(JST).isoformat(),
              "deadline": deadline.isoformat(), "prediction": prediction,
              "algorithm": manifest,
              "sequential_freeze": sealed,
              "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
              "history_sha256": hashlib.sha256((root / "loto7.csv").read_bytes()).hexdigest(),
              "alpha": 0.05, "threshold": 20, "initial_e": 1,
              "research_only": True, "production_promotion": False}
    record["sha256"] = digest(record)
    return record

def persist_initial(root, now):
    """Create only the first research freeze; never overwrite or restart."""
    destination = root / "loto7_agent_output" / "science_recovery_v2_initial.json"
    if destination.exists():
        record = json.loads(destination.read_text())
        payload = dict(record)
        claimed = payload.pop("sha256")
        if digest(payload) != claimed or record["target_round"] != FIRST or claimed != INITIAL_SHA:
            raise ValueError("invalid existing initial freeze")
        return record
    record = prepare(root, now)
    if record["target_round"] != FIRST or record["sha256"] != INITIAL_SHA:
        raise ValueError("original initial freeze required; no regeneration")
    with destination.open("x", encoding="utf-8") as out:
        out.write(json.dumps(record, indent=2, allow_nan=False) + "\n")
    return record

def grade_initial(root):
    """Score only the pinned first freeze against the verified current draw."""
    from research.prospective_recovery_v2 import monitor
    record = persist_initial(root, datetime.now(JST))
    x, _, latest = ledger.validated_draws(root / "loto7.csv")
    frozen = record["sequential_freeze"]
    if latest < FIRST:
        return {"status": "waiting_for_result", "verified_draws": 0,
                "current_e_value": 1.0, "production_promotion": False}
    if latest != FIRST:
        raise ValueError("missed grading window; independent historical evidence required")
    source = root / "loto7_agent_output/source_validation.json"
    check = validate_trusted_source(root / "loto7.csv", source)
    report = json.loads(source.read_text())
    if not check["trusted"] or check["round"] != FIRST or report.get("verification") != "verified_two_result_sources":
        raise ValueError("untrusted result")
    if hashlib.sha256(x[:FIRST-1].tobytes()).hexdigest() != frozen["history_sha"]:
        raise ValueError("historical prefix changed")
    if digest(candidate.manifest(root)) != frozen["manifest_sha"]:
        raise ValueError("algorithm changed")
    actual = [i+1 for i, v in enumerate(x[FIRST-1]) if v]
    grade = dict(target=FIRST, freeze_sha=frozen["record_sha"],
                 verification="verified_two_result_sources", actual=actual,
                 source_sha256=hashlib.sha256(source.read_bytes()).hexdigest())
    return dict(monitor(FIRST, [(frozen, grade)], frozen["manifest_sha"]),
                status="graded", grade=grade)

def prepare_successor(root, now):
    result = grade_initial(root)
    if result["status"] != "graded":
        raise ValueError("first result not verified")
    first = persist_initial(root, now)["sequential_freeze"]
    successor = prepare(root, now, first["record_sha"])
    if successor["target_round"] != FIRST + 1 or successor["sequential_freeze"]["manifest_sha"] != first["manifest_sha"]:
        raise ValueError("invalid successor")
    return {"grade": result["grade"], "next_freeze": successor}

def persist_successor(root, now):
    """Persist a single successor without replacing any existing evidence."""
    destination = root / "loto7_agent_output" / "science_recovery_v2_708.json"
    if destination.exists():
        saved = json.loads(destination.read_text())
        payload = dict(saved)
        claimed = payload.pop("sha256")
        if digest(payload) != claimed:
            raise ValueError("successor evidence changed")
        return saved
    result = prepare_successor(root, now)
    result["sha256"] = digest(result)
    with destination.open("x", encoding="utf-8") as out:
        out.write(json.dumps(result, indent=2, allow_nan=False) + "\n")
    return result

def audit_series(root):
    """Audit contiguous saved research evidence against current history."""
    from research.prospective_recovery_v2 import monitor
    first = persist_initial(root, datetime.now(JST))["sequential_freeze"]
    x, _, latest = ledger.validated_draws(root / "loto7.csv")
    frozen = first
    pairs = []
    out = root / "loto7_agent_output"
    target = FIRST
    while (out / f"science_recovery_v2_{target+1}.json").exists():
        saved = json.loads((out / f"science_recovery_v2_{target+1}.json").read_text())
        payload = dict(saved)
        if digest({k:v for k,v in payload.items() if k != "sha256"}) != payload["sha256"]:
            raise ValueError("invalid successor digest")
        grade = saved["grade"]
        if latest < target or grade["actual"] != [i+1 for i,v in enumerate(x[target-1]) if v]:
            raise ValueError("grade conflicts with history")
        if hashlib.sha256(x[:target-1].tobytes()).hexdigest() != frozen["history_sha"]:
            raise ValueError("history prefix changed")
        pairs.append((frozen, grade))
        frozen = saved["next_freeze"]["sequential_freeze"]
        target += 1
        if frozen["target"] != target or frozen["previous_sha"] != pairs[-1][0]["record_sha"] or frozen["manifest_sha"] != first["manifest_sha"]:
            raise ValueError("broken successor chain")
    result = monitor(FIRST, pairs, first["manifest_sha"])
    return dict(result, pending_target=target, latest=latest,
                status="blocked_pending_publication_audit" if pairs else "waiting_for_result")

def research_report(root, historical=False):
    result = grade_initial(root)
    result["legacy_blocker"] = "missing_original_prefrozen_701"
    result["research_only"] = True
    result["application_gate"] = {
        "promotion_eligible": False,
        "reason": "independent prospective ROI evidence and release review required",
        "auto_production_promotion": False,
    }
    if historical:
        from advanced_validation_lab import historical_research
        x, _, _ = ledger.validated_draws(root / "loto7.csv")
        result["historical_lab"] = historical_research(x)
        result["historical_evidence_type"] = "exploratory_only"
    return result

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--persist-initial", action="store_true")
    parser.add_argument("--grade-initial", action="store_true")
    parser.add_argument("--report", action="store_true")
    parser.add_argument("--historical", action="store_true")
    parser.add_argument("--prepare-successor", action="store_true")
    parser.add_argument("--persist-successor", action="store_true")
    args = parser.parse_args()
    if args.persist_successor:
        print(json.dumps(persist_successor(Path("."), datetime.now(JST)), indent=2, allow_nan=False))
        raise SystemExit(0)
    if args.prepare_successor:
        print(json.dumps(prepare_successor(Path("."), datetime.now(JST)), indent=2, allow_nan=False))
        raise SystemExit(0)
    if args.report:
        print(json.dumps(research_report(Path("."), args.historical), indent=2, allow_nan=False))
        raise SystemExit(0)
    if args.grade_initial:
        print(json.dumps(grade_initial(Path(".")), indent=2, allow_nan=False))
        raise SystemExit(0)
    operation = persist_initial if args.persist_initial else prepare
    print(json.dumps(operation(Path("."), datetime.now(JST)), indent=2, allow_nan=False))
