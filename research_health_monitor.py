"""Four independent research-health axes; read-only, no promotion authority."""
from __future__ import annotations

from priority_binding import observation_matches
import argparse
import hashlib
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

VERSION = "research-health-four-axis-v1"
# Maximum elapsed hours are monitoring tolerances, not guaranteed schedules.
WORKERS = {
    "advanced_lab": ("advanced_validation_lab.yml", 8),
    "always_on": ("always_on_accuracy_research.yml", 4),
    "accuracy_extension": ("accuracy_extension_agent.yml", 192),
    "pair_context": ("pair_context_v2.yml", 36),
    "data_quality": ("research_data_quality_auto.yml", 12),
}


def timestamp(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("naive timestamp")
    return parsed


def operational(run, now, max_hours):
    if not isinstance(run, dict):
        return {"status": "UNCONFIRMED"}
    try:
        if run["head_branch"] != "main" or run["event"] == "pull_request":
            return {"status": "UNCONFIRMED"}
        age = (now - timestamp(run["created_at"])).total_seconds() / 3600
        if age < 0 or type(run["id"]) is not int:
            raise ValueError("invalid run identity or time")
        state = run["status"]
        conclusion = run.get("conclusion")
        if state != "completed":
            label = "RUNNING" if state == "in_progress" else "PENDING"
            if age > max_hours:
                label = "RUN_OVERDUE"
        else:
            label = {"success": "SUCCESS", "failure": "FAILED",
                     "cancelled": "CANCELLED", "skipped": "SKIPPED",
                     "timed_out": "TIMED_OUT"}.get(conclusion, "OTHER_CONCLUSION")
            if label == "SUCCESS" and age > max_hours:
                label = "SUCCESS_BUT_OVERDUE"
        return {"status": label, "run_id": run["id"], "created_at": run["created_at"],
                "conclusion": conclusion, "head_sha": run.get("head_sha"),
                "age_hours": round(age, 3), "tolerance_hours": max_hours}
    except (KeyError, TypeError, ValueError, AttributeError):
        return {"status": "UNCONFIRMED"}


def artifact(record, digest, latest, trusted, *, sha_key, round_key=None, held=False):
    if record is None:
        return {"status": "MISSING_OR_INVALID"}
    seen = record.get(sha_key)
    round_seen = record.get(round_key) if round_key else None
    matched = seen == digest and (round_key is None or
                                  (type(round_seen) is int and round_seen == latest))
    if not trusted:
        status = "SOURCE_UNVERIFIED"
    elif matched:
        status = "CURRENT"
    else:
        status = "STALE_SAFETY_HELD" if held else "STALE_OR_MISMATCHED"
    return {"status": status, "data_sha256": seen, "reported_round": round_seen,
            "matches_current_data": matched}


def row(run, now, worker, safety, freshness, science):
    return {"operation": operational(run, now, WORKERS[worker][1]),
            "safety": safety, "artifact": freshness, "science": science}


def load_optional(path):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else None
    except (OSError, ValueError, UnicodeError):
        return None


def collect(root, runs, now):
    # Imports are deferred so the independent classification tests need no data.
    from joint_set_v2_signal_oos_guard import validate_trusted_source
    from research_cycle_provenance_recovery import check
    from always_on_accuracy_agent import published_continuation
    from research.accuracy_extension_recovery import audit

    root = root.resolve()
    out = root / "loto7_agent_output"
    csv = root / "loto7.csv"
    source_path = out / "source_validation.json"
    digest = hashlib.sha256(csv.read_bytes()).hexdigest()
    source = load_optional(source_path) or {}
    source_digest = hashlib.sha256(source_path.read_bytes()).hexdigest() if source_path.is_file() else None
    latest = (source.get("latest") or {}).get("round")
    try:
        proof = validate_trusted_source(csv, source_path)
        trusted = (proof.get("trusted") is True and bool(proof.get("secondary"))
                   and type(latest) is int and proof.get("round") == latest
                   and (source.get("verification_provenance") or {}).get("draw_csv_sha256") == digest)
    except (OSError, ValueError, TypeError, KeyError):
        trusted = False

    try:
        provenance = check(root) if trusted else {}
        state = provenance.get("status", "SOURCE_UNVERIFIED")
    except (OSError, ValueError, TypeError, KeyError):
        provenance = {}
        state = "PROVENANCE_INVALID"
    held = state == "BLOCKED_MISSING_PREFROZEN_701"
    if state == "READY_FOR_BOUNDED_RESEARCH" and provenance.get("expected_wait") is True:
        state = "WAIT_FOR_NEW_DATA"
    active = provenance.get("continuation")
    current_report = published_continuation(out, active)
    original_state = provenance["original_protocol_status"] if provenance.get("irrecoverable_original_701_inference") else state
    try:
        recovery, _ = audit(root) if trusted else ({}, None)
        recovery_status = recovery.get("status", "SOURCE_UNVERIFIED")
    except (OSError, ValueError, TypeError, KeyError):
        recovery, recovery_status = {}, "RECOVERY_EVIDENCE_INVALID"

    def read(name):
        return load_optional(out / name)

    def fresh(name, key, round_key=None, safety_held=False):
        return artifact(read(name), digest, latest, trusted, sha_key=key,
                        round_key=round_key, held=safety_held)

    no_proof = {"status": "FORECAST_SKILL_NOT_ESTABLISHED", "promotion_authorized": False}
    if active:
        lab_fresh = artifact(current_report["forward"] if current_report else None, digest, latest,
                             trusted, sha_key="draw_sha256", round_key="latest")
        lab_science = "HISTORICAL_ONLY" if current_report else "EVIDENCE_NOT_CURRENT_OR_UNCONFIRMED"
    else:
        lab_fresh = fresh("advanced_validation_lab_summary.json", "historical_data_sha256",
                          safety_held=held)
        lab_science = "ORIGINAL_PROTOCOL_BLOCKED" if held else no_proof["status"]
    readiness = fresh("research_application_readiness.json", "input_draw_sha256",
                      "latest_round", held)
    queue = fresh("research_autonomy_priority_queue.json", "draw_history_sha256",
                  "latest_source_round", held)
    queue_record = read("research_autonomy_priority_queue.json") or {}
    bibliography = out / "research_verified_publications.json"
    bib_sha = hashlib.sha256(bibliography.read_bytes()).hexdigest() if bibliography.is_file() else None
    queue_inputs = queue_record.get("input_evidence_sha256") or {}
    if queue["status"] == "CURRENT" and (not source_digest or not bib_sha
            or not isinstance(queue_inputs, dict) or not observation_matches(root, queue_record)
            or (active and (queue_inputs.get("recovery") != active["recovery_sha256"]
                            or queue_record.get("observation_only") is True))
            or queue_inputs.get("source") != source_digest
            or queue_inputs.get("bibliography") != bib_sha):
        queue["status"] = "STALE_SAFETY_HELD" if held else "STALE_OR_MISMATCHED"
    activity = read("always_on_accuracy_research_state.json")
    heartbeat = {"status": "MISSING_OR_INVALID"}
    if activity and activity.get("read_only_scientific_activity") is True and activity.get("promotion_authorized") is False:
        try:
            age = (now - timestamp(activity["last_activity_jst"])).total_seconds() / 3600
            heartbeat = {"status": ("SOURCE_UNVERIFIED" if not trusted else
                         "STALE_OR_MISMATCHED" if (activity.get("latest_resolved_round") != latest
                                                  or (active and not current_report) or age > 4 or age < 0) else
                         "CURRENT"), "reported_round": activity.get("latest_resolved_round"),
                         "last_activity_at": activity["last_activity_jst"]}
        except (KeyError, TypeError, ValueError, AttributeError):
            pass
    qa = read("research_data_quality_auto_report.json")
    qa_artifact = artifact(
        {"sha": (qa.get("source_sha256") or {}).get("draw"), "round": qa.get("latest_history_round")}
        if qa else None, digest, latest, trusted, sha_key="sha", round_key="round")
    if qa_artifact["status"] == "CURRENT":
        try:
            age = (now - timestamp(qa["checked_at_jst"])).total_seconds() / 3600
            qa_artifact["last_activity_at"] = qa["checked_at_jst"]
            if (qa.get("source_sha256") or {}).get("source") != source_digest or not 0 <= age <= 12:
                qa_artifact["status"] = "STALE_OR_MISMATCHED"
        except (KeyError, TypeError, ValueError, AttributeError):
            qa_artifact["status"] = "MISSING_OR_INVALID"
    pair = read("pair_context_v2_validation.json")
    pair_artifact = artifact(pair, digest, latest, trusted, sha_key="data_sha256",
                             round_key="history_draws")
    implementation = root / "pair_context_v2.py"
    if pair_artifact["status"] == "CURRENT" and (
            not implementation.is_file() or pair.get("implementation_sha256")
            != hashlib.sha256(implementation.read_bytes()).hexdigest()):
        pair_artifact["status"] = "STALE_OR_MISMATCHED"
    pair_status = ("HISTORICAL_ONLY" if pair_artifact["status"] == "CURRENT"
                   and pair.get("historical_selection_only") is True
                   and (pair.get("numerical_verification") or {}).get("status") == "pass"
                   and pair.get("int64_corrupted_cooccurrence_cells") == 0
                   and pair.get("prospective_edge_confirmed") is False
                   and pair.get("promotion_authorized") is False else "EVIDENCE_NOT_CURRENT_OR_UNCONFIRMED")
    recovery_artifact = {
        "status": {"WAITING_FOR_RESULT": "CURRENT_PREFROZEN",
                   "READY_TO_GRADE": "GRADE_PENDING"}.get(recovery_status, "UNCONFIRMED"),
        "latest": recovery.get("latest"), "pending_target": recovery.get("pending_target"),
    }
    recovery_science = {"status": "PROSPECTIVE_MONITORING" if recovery else "UNCONFIRMED",
                        "verified_draws": recovery.get("verified_draws"),
                        "current_e_value": recovery.get("current_e_value"),
                        "threshold": recovery.get("threshold"),
                        "threshold_crossed": recovery.get("threshold_crossed"),
                        "forecast_skill_established": False, "promotion_authorized": False}
    workers = {
        "advanced_lab": row(runs.get("advanced_lab"), now, "advanced_lab", state,
                            lab_fresh, {"status": lab_science,
                                        "promotion_authorized": False}),
        "always_on": row(runs.get("always_on"), now, "always_on", state,
                         {"heartbeat": heartbeat, "readiness": readiness, "priority_queue": queue}, no_proof),
        "accuracy_extension": row(runs.get("accuracy_extension"), now, "accuracy_extension",
                                  {"legacy": original_state, "independent": recovery_status},
                                  recovery_artifact, recovery_science),
        "pair_context": row(runs.get("pair_context"), now, "pair_context",
                            "RESEARCH_ONLY" if pair_status == "HISTORICAL_ONLY" else "UNCONFIRMED",
                            pair_artifact, {"status": pair_status, "promotion_authorized": False}),
        "data_quality": row(runs.get("data_quality"), now, "data_quality",
                            qa.get("quality_condition", "UNCONFIRMED") if qa_artifact["status"] == "CURRENT" else "UNCONFIRMED",
                            qa_artifact, {"status": "NOT_A_FORECAST_TEST", "promotion_authorized": False}),
    }
    return {"version": VERSION, "checked_at": now.isoformat(), "latest_source_round": latest,
            "source_trusted": trusted, "draw_sha256": digest, "source_sha256": source_digest,
            "workers": workers, "forecast_skill_established": False,
            "production_change_authorized": False, "new_trials_authorized": False}


def fetch_runs(repo):
    result = {}
    for name, (workflow, _) in WORKERS.items():
        endpoint = f"repos/{repo}/actions/workflows/{workflow}/runs?branch=main&per_page=10"
        try:
            payload = json.loads(subprocess.check_output(
                ["gh", "api", endpoint], text=True, timeout=30))
            valid = [run for run in payload["workflow_runs"]
                     if run.get("head_branch") == "main" and run.get("event") != "pull_request"
                     and (run.get("head_repository") or {}).get("full_name") == repo]
            result[name] = max(valid, key=lambda r: timestamp(r["created_at"])) if valid else None
        except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
            result[name] = None
    return result


def markdown(report):
    lines = ["# Four-axis research health", "",
             f"Checked: {report['checked_at']} | source round: {report['latest_source_round']} | trusted: {report['source_trusted']}",
             "", "| Worker | Operation | Safety | Artifact | Science |",
             "|---|---|---|---|---|"]
    def fmt(value):
        if isinstance(value, dict):
            if "status" in value:
                return value["status"]
            return "; ".join(f"{k}: {fmt(v)}" for k, v in value.items())
        return str(value).replace("|", "/").replace("\n", " ")
    for name, worker in report["workers"].items():
        lines.append("| " + " | ".join([name] + [fmt(worker[k]) for k in
                    ("operation", "safety", "artifact", "science")]) + " |")
    lines.extend(["", "Workflow success is not proof of artifact freshness or forecast skill.",
                  "No model, budget, frozen evidence or Production change is authorized."])
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, default=Path("."))
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--repository", default=os.getenv("GITHUB_REPOSITORY"))
    args = parser.parse_args()
    report = collect(args.repo_root, fetch_runs(args.repository) if args.repository else {},
                     datetime.now(timezone.utc))
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "research_health.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (args.output_dir / "research_health.md").write_text(markdown(report), encoding="utf-8")


if __name__ == "__main__":
    main()
