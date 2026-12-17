#!/usr/bin/env python3
"""Bounded operations recovery; never a scientific or Production authority."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
from datetime import datetime, timedelta, timezone

from research_health_monitor import WORKERS, collect, fetch_runs, timestamp

REPO = "Joker7822/LOTO7_AI_AGENT"
TARGET = "pair_context_v2.yml"
QUALITY_WORKFLOW_REF = REPO + "/.github/workflows/research_data_quality_auto.yml@refs/heads/main"
VERSION = "bounded-research-recovery-v1"
COOLDOWN = timedelta(hours=24)
FAILURES = {"failure", "timed_out", "cancelled", "startup_failure", "action_required"}
ACTIVE = {"queued", "in_progress", "waiting", "requested", "pending"}
AUTHORITY = ("forecast_skill_established", "production_change_authorized", "new_trials_authorized")
SAFE_EVENTS = {"schedule", "workflow_run"}
PAIR_PATH = "loto7_agent_output/pair_context_v2_validation.json"
PROTECTED = re.compile(
    r"^(?:loto7\.csv$|loto7_evolving_agent\.py$|pair_context_v2\.py$|"
    r"\.github/workflows/pair_context_v2\.yml$|research/|"
    r"loto7_agent_output/(?:source_validation\.json$|"
    r"[^/]*(?:forecast|prediction|champion|freeze|registration|registry|grade|"
    r"budget|guard|science_recovery_v2|production|holdout|accuracy_extension|continuous_learning|joint_set_v2_signal|r25)[^/]*$))",
    re.I,
)
# Every protected-path change is conservatively treated as a new baseline;
# other main jobs can legitimately mutate these files, so do not attribute it
# to the candidate worker. The controller itself never writes repo files.


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], timeout=30)


def sha_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def valid_sha(value):
    return isinstance(value, str) and bool(re.fullmatch(r"[0-9a-f]{40}", value))


def classify(worker):
    """Multiple independent observations, not a fabricated root cause."""
    op = worker["operation"]["status"]
    safety = worker["safety"]
    safety = list(safety.values()) if isinstance(safety, dict) else [safety]
    artifacts = worker["artifact"]
    artifacts = [artifacts] if "status" in artifacts else list(artifacts.values())
    flags = []
    if op == "TIMED_OUT" or op == "RUN_OVERDUE":
        flags.append("EXECUTION_OVERTIME")
    elif op in {"FAILED", "CANCELLED", "OTHER_CONCLUSION"}:
        flags.append("EXECUTION_ENDED_UNSUCCESSFULLY_CAUSE_UNKNOWN")
    elif op in {"SUCCESS_BUT_OVERDUE", "UNCONFIRMED", "SKIPPED"}:
        flags.append("EXECUTION_NOT_CURRENT_OR_UNCONFIRMED")
    if any(x == "BLOCKED_MISSING_PREFROZEN_701" for x in safety):
        flags.append("IRRECOVERABLE_ORIGINAL_PRE_FREEZE")
    if any(x in {"WAIT_FOR_NEW_DATA", "WAITING_FOR_RESULT", "WAIT_FOR_INDEPENDENT_SOURCE",
                 "WAIT_FOR_RESEARCH_GUARD"} for x in safety):
        flags.append("EXPECTED_WAIT")
    if any(x in {"PROVENANCE_INVALID", "RECOVERY_EVIDENCE_INVALID", "INVALID_SCIENTIFIC_REVIEW",
                 "SOURCE_UNVERIFIED", "UNCONFIRMED"} for x in safety):
        flags.append("EVIDENCE_OR_SAFETY_UNCONFIRMED")
    if any(a["status"] in {"STALE_SAFETY_HELD", "MISSING_OR_INVALID", "STALE_OR_MISMATCHED",
                          "SOURCE_UNVERIFIED", "UNCONFIRMED"} for a in artifacts):
        flags.append("ARTIFACT_NOT_CURRENT_OR_SAFETY_HELD")
    if "attention" in safety:
        flags.append("DATA_QUALITY_ATTENTION")
    return flags or ["NO_CLASSIFIED_OPERATIONAL_INCIDENT"]


def api(repo, endpoint):
    # Argument vector only: never run arbitrary commands from reports.
    return json.loads(subprocess.check_output(
        ["gh", "api", f"repos/{repo}/{endpoint}"], text=True, timeout=30))


def history(repo, now):
    data = api(repo, f"actions/workflows/{TARGET}/runs?branch=main&per_page=100")
    rows = data["workflow_runs"]
    if not isinstance(rows, list) or not rows:
        raise ValueError("missing workflow history")
    valid = []
    seen = set()
    for r in rows:
        if r.get("head_branch") != "main" or r.get("event") == "pull_request" or (r.get("head_repository") or {}).get("full_name") != repo:
            continue
        created, updated = timestamp(r["created_at"]), timestamp(r["updated_at"])
        if (not 0 < r["id"] < 2**53 or type(r["id"]) is not int or r["id"] in seen
                or not valid_sha(r.get("head_sha")) or not created <= updated <= now
                or type(r.get("run_attempt")) is not int or r["run_attempt"] < 1
                or r.get("status") not in ACTIVE | {"completed"}):
            raise ValueError("invalid main workflow metadata")
        seen.add(r["id"])
        valid.append(r)
    valid.sort(key=lambda x: (timestamp(x["created_at"]), x["id"]), reverse=True)
    if not valid or (len(rows) == 100 and timestamp(valid[-1]["created_at"]) >= now - COOLDOWN):
        raise ValueError("incomplete cooldown history")
    return valid


def pair_evidence(root, health):
    """Independent of workflow conclusion; verify source, implementation and recorded numerical checks."""
    p = json.loads((root / PAIR_PATH).read_bytes())
    s = json.loads((root / "loto7_agent_output/source_validation.json").read_bytes())
    pair = health["workers"]["pair_context"]
    n = p["numerical_verification"]
    return (
        health["source_trusted"] is True
        and all(health.get(k) is False for k in AUTHORITY)
        and pair["safety"] == "RESEARCH_ONLY"
        and pair["artifact"]["status"] == "CURRENT"
        and pair["science"]["status"] == "HISTORICAL_ONLY"
        and type(p["history_draws"]) is int
        and p["history_draws"] == health["latest_source_round"] == s["latest"]["round"]
        and p["data_sha256"] == health["draw_sha256"] == sha_file(root / "loto7.csv")
        and health["source_sha256"] == sha_file(root / "loto7_agent_output/source_validation.json")
        and p["latest_draw_date"] == s["latest"]["date"]
        and p["implementation_sha256"] == sha_file(root / "pair_context_v2.py")
        and n["status"] == "pass" and n["matrix_cells_checked"] == 37**2
        and n["independent_method"] == "pairwise_boolean_intersection_counts"
        and all(n.get(k) is True for k in ("diagonal_marginals_verified", "symmetry_verified",
                 "int64_cast_before_matrix_product", "fail_closed_on_any_mismatch", "historical_only"))
        and n["automatic_model_promotion_authorized"] is False
        and type(p["int64_corrupted_cooccurrence_cells"]) is int
        and p["int64_corrupted_cooccurrence_cells"] == 0
        and p["historical_selection_only"] is True
        and all(p.get(k) is False for k in ("prospective_edge_confirmed", "production_changed",
                                           "future_oos_changed", "promotion_authorized"))
    )


def compare_protected(root, baseline):
    """Baseline is the GitHub-recorded run head, not a reconstructed freeze."""
    if not valid_sha(baseline):
        raise ValueError("invalid comparison baseline")
    git(root, "merge-base", "--is-ancestor", baseline, "HEAD")
    if git(root, "status", "--porcelain", "--untracked-files=no").strip():
        raise ValueError("tracked checkout changed")
    paths = git(root, "diff", "--name-only", "-z", "--no-renames", baseline, "HEAD").decode().split("\0")
    changed = sorted(p for p in paths if PROTECTED.search(p))
    return {"baseline_sha": baseline, "protected_paths_unchanged": not changed,
            "protected_difference_count": len(changed)}


def assess(root, rows, health, now):
    """One retry per 24h, never retry a retry or an ambiguous failure."""
    out = {"decision": "NO_DISPATCH", "reasons": [], "verification": "NOT_APPLICABLE",
           "candidate_run_id": None, "comparison": None, "recent_dispatches": 0}
    latest = rows[0]
    recent = [r for r in rows if r["event"] == "workflow_dispatch"
              and timestamp(r["updated_at"]) >= now - COOLDOWN]
    out["recent_dispatches"] = len(recent)
    # A dispatch is not necessarily ours: user-triggered runs are treated just
    # as conservatively. No claim of causation or ownership is made.
    if latest["event"] == "workflow_dispatch" and len(rows) >= 2 and rows[1].get("conclusion") == "timed_out":
        out["candidate_run_id"] = latest["id"]
        out["previous_timeout_run_id"] = rows[1]["id"]
        if latest["status"] != "completed":
            out["verification"] = "AWAITING_RECOVERY_RUN"
        elif latest.get("conclusion") != "success":
            out["verification"] = "RECOVERY_RUN_NOT_SUCCESSFUL"
        else:
            out["comparison"] = compare_protected(root, rows[1]["head_sha"])
            if not out["comparison"]["protected_paths_unchanged"]:
                out["verification"] = "BASELINE_CHANGED_ATTRIBUTION_UNCONFIRMED"
            elif pair_evidence(root, health):
                out["verification"] = "OPERATION_AND_CURRENT_DIAGNOSTIC_VERIFIED"
            else:
                out["verification"] = "SUCCESS_WITH_UNVERIFIED_DIAGNOSTIC"
        out["reasons"].append("DISPATCH_ALREADY_OBSERVED_NO_CHAIN_RETRY")
        return out
    if any(r["status"] in ACTIVE for r in rows):
        out["reasons"].append("ACTIVE_RUN_PRESENT")
    if recent:
        out["reasons"].append("DISPATCH_COOLDOWN_24H")
    if latest["status"] != "completed" or latest.get("conclusion") != "timed_out":
        out["reasons"].append("NO_CONFIRMED_TIMEOUT")
    if latest["event"] not in SAFE_EVENTS or latest["run_attempt"] != 1:
        out["reasons"].append("NON_ROUTINE_RUN_OR_RETRY")
    if len(rows) < 2 or rows[1]["status"] != "completed" or rows[1].get("conclusion") != "success":
        out["reasons"].append("REPEATED_OR_UNCONFIRMED_FAILURE_REVIEW_REQUIRED")
    if timestamp(latest["updated_at"]) < now - COOLDOWN:
        out["reasons"].append("TIMEOUT_TOO_OLD")
    if not pair_evidence(root, health):
        out["reasons"].append("SOURCE_OR_NUMERICAL_DIAGNOSTIC_UNVERIFIED")
    if out["reasons"]:
        return out
    out["comparison"] = compare_protected(root, latest["head_sha"])
    if not out["comparison"]["protected_paths_unchanged"]:
        out["reasons"].append("PROTECTED_BASELINE_CHANGED")
        return out
    out["candidate_run_id"] = latest["id"]
    out["decision"] = "ELIGIBLE_SINGLE_DIAGNOSTIC_DISPATCH"
    return out


def audit(root, repo, now, health):
    result = {"version": VERSION, "checked_at": now.isoformat(),
              "latest_source_round": health.get("latest_source_round"),
              "observations": {k: classify(health["workers"][k]) for k in WORKERS},
              "target": TARGET, "dispatch": "NOT_REQUESTED", **dict.fromkeys(AUTHORITY, False)}
    try:
        rows = history(repo, now)
        result.update(assess(root, rows, health, now))
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, AttributeError, OverflowError, UnicodeError):
        result.update(decision="NO_DISPATCH", reasons=["EVIDENCE_OR_API_UNAVAILABLE"],
                      verification="UNCONFIRMED")
    return result


def execute(root, repo, report):
    if (repo != REPO or os.environ.get("GITHUB_REPOSITORY") != REPO
        or os.environ.get("GITHUB_REF") != "refs/heads/main"
        or os.environ.get("GITHUB_EVENT_NAME") not in {"schedule", "workflow_dispatch", "push"}
        or os.environ.get("GITHUB_WORKFLOW_REF") != QUALITY_WORKFLOW_REF):
        raise ValueError("dispatch forbidden outside existing main quality workflow")
    if report["decision"] != "ELIGIBLE_SINGLE_DIAGNOSTIC_DISPATCH":
        return
    quality = json.loads((root / "loto7_agent_output/research_data_quality_auto_report.json").read_bytes())
    if (quality.get("requested_recovery_workflow") is not None
        or any(quality.get(k) is not False for k in ("auto_corrected_lottery_numbers",
                "production_or_champion_modified", "registered_future_oos_modified"))
        or type(quality.get("new_optimizer_trials")) is not int or quality["new_optimizer_trials"] != 0):
        report["dispatch"] = "SUPPRESSED_EXISTING_QUALITY_RECOVERY_OR_UNSAFE"
        return
    # Do not dispatch from arbitrary report inputs; rerun source and history
    # checks against the latest local main immediately before the single call.
    moment = datetime.now(timezone.utc)
    latest = audit(root, repo, moment, collect(root, fetch_runs(repo), moment))
    if latest["decision"] != report["decision"] or latest.get("candidate_run_id") != report.get("candidate_run_id"):
        report["dispatch"] = "SUPPRESSED_RECHECK_CHANGED"
        return
    head = git(root, "rev-parse", "HEAD").decode().strip()
    try:
        remote = api(repo, "git/ref/heads/main")["object"]["sha"]
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        report["dispatch"] = "SUPPRESSED_MAIN_UNCONFIRMED"
        return
    if remote != head:
        report["dispatch"] = "SUPPRESSED_MAIN_ADVANCED"
        return
    # Exactly one API request, no retry of an ambiguous response.
    try:
        subprocess.run(["gh", "workflow", "run", TARGET, "--repo", REPO, "--ref", "main",
                        "-f", f"recovery_run_id={latest['candidate_run_id']}"],
                       check=True, timeout=45, capture_output=True)
        report["dispatch"] = "REQUEST_ACCEPTED_NOT_YET_VERIFIED"
    except (OSError, subprocess.SubprocessError):
        report["dispatch"] = "REQUEST_OUTCOME_UNKNOWN_NO_IMMEDIATE_RETRY"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, default=Path("."))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--health-report", type=Path)
    parser.add_argument("--dispatch", action="store_true")
    args = parser.parse_args()
    root = args.repo_root.resolve()
    if args.output.resolve().is_relative_to(root):
        raise ValueError("reports must stay outside repository")
    if args.dispatch and args.health_report:
        raise ValueError("dispatch requires a fresh independent health collection")
    now = datetime.now(timezone.utc)
    repo = os.environ.get("GITHUB_REPOSITORY", REPO)
    health = json.loads(args.health_report.read_bytes()) if args.health_report else collect(root, fetch_runs(repo), now)
    result = audit(root, repo, now, health)
    if args.dispatch:
        execute(root, repo, result)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
