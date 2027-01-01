"""Continue the independent #707 recovery, without modifying the failed #701 protocol."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from datetime import datetime
from pathlib import Path

import accuracy_extension_agent as candidate
import continuous_learning_agent as ledger
from joint_set_v2_signal_oos_guard import validate_trusted_source
from research import science_recovery_v2 as science
from research.prospective_recovery_v2 import monitor, seal, JST

FIRST = science.FIRST
TRUST = "verified_two_result_sources"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha_bytes(raw):
    return hashlib.sha256(raw).hexdigest()


def legacy_status(root):
    """Only classify the known missed original freeze; never erase or re-register."""
    out = root / "loto7_agent_output"
    reg = json.loads((out / candidate.REG).read_text())
    state = json.loads((out / candidate.STATE).read_text())
    require(reg["algorithm_manifest"] == candidate.manifest(root)
            and reg["start_target_round"] == 701 and reg["promotion_role"] == "diagnostic_only"
            and state["manifest_sha256"] == reg["algorithm_manifest"]["manifest_sha256"],
            "legacy algorithm or state changed")
    require(state["trusted_draws"] == 0 and state.get("current_target_round") is None
            and all(not (out / name).exists() for name in (candidate.REGISTRY, candidate.FREEZES, candidate.GRADES)),
            "legacy evidence exists; explicit review required")
    return "BLOCKED_MISSING_PREFROZEN_701"


def check_source_record(report, x, clean, target):
    """Validate the archived corroboration against the same historical draw."""
    row = clean.iloc[target-1]
    expected = {"round": target, "date": row["抽せん日"].date().isoformat(),
                "main": [i+1 for i, v in enumerate(x[target-1]) if v],
                "bonus": sorted(int(v) for v in str(row["ボーナス数字"]).split())}
    require(report.get("status") == "ok" and report.get("verification") == TRUST
            and report.get("latest") == expected, "archived result mismatch")
    provenance = report.get("verification_provenance") or {}
    require(provenance.get("independent_domains") is True
            and provenance.get("primary_domain") and provenance.get("secondary_domain")
            and provenance["primary_domain"] != provenance["secondary_domain"]
            and isinstance(provenance.get("draw_csv_sha256"), str)
            and len(provenance["draw_csv_sha256"]) == 64, "archived source provenance missing")
    require(any(isinstance(rec, dict) and all(rec.get(k) == v for k, v in expected.items())
                for rec in (report.get("sources") or {}).values()), "archived secondary source mismatch")
    return expected


def check_freeze(record, x, clean, manifest, previous, target):
    require(record["target_round"] == target and record["research_only"] is True
            and record["production_promotion"] is False
            and record["algorithm"] == manifest
            and record["sha256"] == science.digest({k:v for k,v in record.items() if k != "sha256"}),
            "recovery freeze envelope mismatch")
    frozen = record["sequential_freeze"]
    history = sha_bytes(x[:target-1].tobytes())
    require(target-1 <= len(x) and frozen["history_sha"] == history
            and frozen["manifest_sha"] == science.digest(manifest)
            and frozen["previous_sha"] == previous
            and frozen["target"] == target, "recovery freeze prefix/chain mismatch")
    require(frozen == seal(target, target-1, datetime.fromisoformat(frozen["draw_date"]).date(),
                          datetime.fromisoformat(frozen["frozen_at"]), frozen["inclusion"],
                          frozen["manifest_sha"], history, previous), "invalid pending freeze")
    require(record["deadline"] == frozen["draw_date"]+"T00:00:00+09:00"
            and record["frozen_at_jst"] == frozen["frozen_at"]
            and [float(v) for v in record["prediction"]["inclusion_p_canonical"]] == frozen["inclusion"],
            "recovery freeze vector or timestamp mismatch")
    if target <= len(x):
        require(frozen["draw_date"] == clean.iloc[target-1]["抽せん日"].date().isoformat(),
                "freeze draw date differs from verified history")
    return frozen


def audit(root, *, include_series=False):
    root = root.resolve()
    out = root / "loto7_agent_output"
    legacy = legacy_status(root)
    x, clean, latest = ledger.validated_draws(root / "loto7.csv")
    initial_path = out / "science_recovery_v2_initial.json"
    require(initial_path.is_file(), "original #707 freeze missing")
    initial = json.loads(initial_path.read_text())
    require(initial["sha256"] == science.INITIAL_SHA, "original #707 freeze digest changed")
    manifest = candidate.manifest(root)
    frozen = check_freeze(initial, x, clean, manifest, "0"*64, FIRST)
    target = FIRST
    pairs = []
    paths = sorted(out.glob("science_recovery_v2_[0-9]*.json"), key=lambda p:int(p.stem.rsplit("_",1)[-1]))
    for path in paths:
        require(path.name == f"science_recovery_v2_{target+1}.json", "missing or duplicate successor")
        saved = json.loads(path.read_text())
        require(saved["sha256"] == science.digest({k:v for k,v in saved.items() if k!="sha256"}),
                "successor digest mismatch")
        require(target <= latest, "grade without resolved draw")
        grade = saved["grade"]
        raw = saved["source_report_json"].encode("utf-8")
        require(sha_bytes(raw) == grade["source_sha256"], "archived source hash mismatch")
        expected = check_source_record(json.loads(raw), x, clean, target)
        require(grade["actual"] == expected["main"], "grade actual mismatch")
        pairs.append((frozen, grade))
        previous = frozen["record_sha"]
        target += 1
        frozen = check_freeze(saved["next_freeze"], x, clean, manifest, previous, target)
    stats = monitor(FIRST, pairs, science.digest(manifest), include_series=include_series)
    require(latest <= target, "missed prospective grading window; no retrospective backfill")
    return {**stats, "legacy_status": legacy, "pending_target": target, "latest": latest,
            "status": "READY_TO_GRADE" if latest == target else "WAITING_FOR_RESULT"}, frozen


def advance(root, now=None):
    root = root.resolve()
    out = root / "loto7_agent_output"
    now = now or datetime.now(JST)
    report, frozen = audit(root)
    if report["status"] != "READY_TO_GRADE":
        return report
    x, clean, latest = ledger.validated_draws(root / "loto7.csv")
    source = out / "source_validation.json"
    checked = validate_trusted_source(root / "loto7.csv", source)
    if not checked.get("trusted"):
        return {**report, "status": "AWAITING_TWO_SOURCE_RESULT"}
    raw = source.read_bytes()
    src = json.loads(raw)
    require(checked["round"] == latest and checked.get("secondary")
            and src["verification_provenance"]["draw_csv_sha256"] == sha_bytes((root / "loto7.csv").read_bytes()),
            "current verified source fingerprint mismatch")
    expected = check_source_record(src, x, clean, latest)
    next_record = science.prepare(root, now, frozen["record_sha"])
    check_freeze(next_record, x, clean, candidate.manifest(root), frozen["record_sha"], latest+1)
    grade = {"target": latest, "freeze_sha": frozen["record_sha"], "verification": TRUST,
             "actual": expected["main"], "source_sha256": sha_bytes(raw)}
    payload = {"grade": grade, "source_report_json": raw.decode("utf-8"), "next_freeze": next_record}
    payload["sha256"] = science.digest(payload)
    destination = out / f"science_recovery_v2_{latest+1}.json"
    # One append-only file, containing both grade and successor, prevents
    # an intermediate grade-without-freeze state. The workflow commits atomically.
    with destination.open("x", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, indent=2, allow_nan=False)+"\n")
    result, _ = audit(root)
    return {**result, "status": "GRADED_AND_NEXT_PREFROZEN", "saved_file": destination.name}


def write_required(report):
    """Only an audited unresolved grade may start the privileged writer."""
    status = report.get("status")
    latest = report.get("latest")
    target = report.get("pending_target")
    require(type(latest) is int and type(target) is int and target >= FIRST,
            "invalid audited target")
    require((status == "READY_TO_GRADE" and latest == target)
            or (status == "WAITING_FOR_RESULT" and latest == target - 1),
            "unexpected or inconsistent audited status")
    return status == "READY_TO_GRADE"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, default=Path("."))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--github-output", action="store_true")
    args = parser.parse_args()
    result = advance(args.repo_root) if args.apply else audit(args.repo_root)[0]
    if args.github_output:
        required = write_required(result)
        with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as handle:
            handle.write("write_required=" + str(required).lower() + "\n")
    print(json.dumps(result, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
