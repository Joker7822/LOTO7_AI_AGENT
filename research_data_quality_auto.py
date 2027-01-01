#!/usr/bin/env python3
"""Automatic data-quality audit with narrow, existing-workflow recovery requests.

No draw result is edited or invented, and no prospective evidence, model,
budget or Production files are written. On a genuine overdue official draw
the only authorized source recovery is the existing Friday watchdog; for a
trusted draw with a stale registered scientific report, the existing lab.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

import numpy as np

from fetch_validate import schedule_unavailable
from joint_set_v2_signal_oos_guard import validate_trusted_source, _numbers
from loto7_evolving_agent import make_history, read_csv_flexible
import loto7_v4_runner as v4
from priority_binding import recovery_digest
from research_cycle_provenance_recovery import check, missing_original_first_freeze

VERSION = "autonomous-data-quality-recovery-v1"
JST = timezone(timedelta(hours=9))
OUTPUT = "research_data_quality_auto_report.json"
MARKDOWN = "research_data_quality_auto_report.md"
MIN_POST_DRAW_DELAY_MINUTES = 30
ALLOWED_RECOVERY = {
    "friday_result_check_watchdog.yml", "advanced_validation_lab.yml",
    "always_on_accuracy_research.yml"
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("invalid independent research data-quality input")
    return value


def audit(root: Path, *, now: datetime | None = None) -> dict:
    root = root.resolve()
    out = root / "loto7_agent_output"
    files = {
        "draw": root / "loto7.csv",
        "source": out / "source_validation.json",
        "guard": out / "research_cycle_guard.json",
        "science": out / "advanced_validation_lab_summary.json",
        "queue": out / "research_autonomy_priority_queue.json",
        "bibliography": out / "research_verified_publications.json",
    }
    before = {k: sha(p) for k, p in files.items()}
    # Absence is part of the original protocol's evidence, not a cache miss.
    provenance_paths = tuple(out / name for name in (
        "accuracy_extension_agent_registration.json",
        "accuracy_extension_agent_state.json",
        "accuracy_extension_agent_freezes.jsonl",
        "accuracy_extension_agent_grades.jsonl",
        "accuracy_extension_agent_registry.json",
    ))

    def original_provenance_snapshot() -> dict:
        return {p.name: sha(p) if p.is_file() else None for p in provenance_paths}

    original_provenance = original_provenance_snapshot()
    independent_sha = recovery_digest(out)
    now = (now or datetime.now(JST)).astimezone(JST)
    raw = read_csv_flexible(files["draw"])
    x, clean = make_history(raw)
    if len(x) < 20 or not np.all(x.sum(axis=1) == 7):
        raise ValueError("historical main numbers invalid")
    rounds = [v4.parse_round(v) for v in clean["回別"]]
    if rounds != list(range(1, len(x) + 1)):
        raise ValueError("missing, repeated or reordered draw rounds")
    dates = [v.date() for v in clean["抽せん日"]]
    if dates != sorted(set(dates)):
        raise ValueError("duplicate or nonmonotone historical draw dates")
    for i in range(len(x)):
        bonus = _numbers(clean.iloc[i]["ボーナス数字"], 2, "historical bonus")
        main = {int(j) + 1 for j in np.flatnonzero(x[i])}
        if set(bonus) & main:
            raise ValueError("historical bonus overlaps main numbers")
    status = validate_trusted_source(files["draw"], files["source"])
    source = load(files["source"])
    guard = load(files["guard"])
    science = load(files["science"])
    queue = load(files["queue"])
    biblio = load(files["bibliography"])
    latest = len(x)
    if status.get("round") != latest:
        raise ValueError("latest independently checked round disagrees with history")
    verified = (status.get("trusted") is True
                and source.get("verification") == "verified_two_result_sources"
                and source.get("verification_provenance", {}).get("draw_csv_sha256")
                    == before["draw"])
    if guard.get("mode") not in {"WAIT_FOR_NEW_DATA", "VALIDATION_ONLY", "SEARCH"}:
        raise ValueError("invalid bound research budget")
    trials = guard.get("signal_trials_this_data")
    limit = guard.get("max_signal_trials_per_data")
    if (type(trials) is not int or type(limit) is not int or
            trials < 0 or limit < trials):
        raise ValueError("research trial budget inconsistent")

    sources = source.get("sources")
    if not isinstance(sources, dict) or not isinstance(sources.get("official_schedule"), dict):
        raise ValueError("invalid official schedule")
    official = sources["official_schedule"]
    target = official.get("round")
    due_date = official.get("date")
    issues = []
    due = None
    if schedule_unavailable(sources):
        # Do not invent a weekly deadline during an outage or holiday.
        # Continue validating the ledger, budget and queue below.
        issues.append("DRAW_SCHEDULE_UNVERIFIED")
    else:
        if "status" in official or type(target) is not int or target < latest or target > latest + 1:
            raise ValueError("unexpected official schedule target")
        if not isinstance(due_date, str):
            raise ValueError("missing official schedule date")
        scheduled_day = date.fromisoformat(due_date)
        if scheduled_day.weekday() != 4:
            raise ValueError("official lottery schedule does not name a Friday")
        due = datetime.combine(
            scheduled_day, time(20, 0), JST
        ) + timedelta(minutes=MIN_POST_DRAW_DELAY_MINUTES)
    overdue = due is not None and target == latest + 1 and now >= due
    next_draw_wait = (target == latest + 1 and now < due) if due is not None else None
    if not verified:
        issues.append("SOURCE_TWO_PROVIDER_CONFIRMATION_REQUIRED")
    if overdue:
        issues.append("OFFICIAL_RESULT_PAST_DUE")
    if guard.get("data_sha256") != before["draw"]:
        issues.append("RESEARCH_BUDGET_GUARD_STALE")
    original_freeze_blocked = missing_original_first_freeze(out, latest)
    science_stale = science.get("historical_data_sha256") != before["draw"]
    active = None
    if (original_freeze_blocked and verified and latest >= 707
            and (out / "science_recovery_v2_initial.json").is_file()):
        active = check(root)["continuation"]
    hourly_held = original_freeze_blocked and not active
    if hourly_held:
        issues.append("BLOCKED_MISSING_PREFROZEN_701")
    elif science_stale and not active:
        issues.append("REGISTERED_SCIENCE_OUTDATED")

    queue_source_sha = queue.get("input_evidence_sha256", {}).get("source")
    queue_pub_sha = queue.get("input_evidence_sha256", {}).get("bibliography")
    queue_stale = (queue.get("version") != "research-priority-orchestrator-v1"
                   or queue.get("draw_history_sha256") != before["draw"]
                   or queue_source_sha != before["source"]
                   or queue_pub_sha != before["bibliography"])
    if active:
        from always_on_accuracy_agent import published_continuation
        queue_stale = (queue_stale or queue.get("authority", {}).get("scope") != "audited_advisory_queue_only"
                       or queue["input_evidence_sha256"].get("recovery") != independent_sha
                       or published_continuation(out, active) is None)
    if queue_stale:
        issues.append("PRIORITY_QUEUE_HELD_BY_ORIGINAL_FREEZE_BLOCK"
                      if hourly_held
                      else "REGENERATE_PRIORITY_QUEUE_AFTER_SOURCE_UPDATE")
    tasks = queue.get("tasks")
    if not isinstance(tasks, list) or len(tasks) > 25:
        raise ValueError("invalid bounded priority queue")
    if (queue.get("authority", {}).get("production_or_champion_update") is not False
            or queue.get("authority", {}).get("workflows_dispatched") is not False
            or any(not isinstance(x, dict) or
                   x.get("forecast_or_production_change_authorized") is not False or
                   x.get("new_optimizer_trials_authorized") is not False
                   for x in tasks)):
        raise ValueError("priority queue attempts forbidden model authority")

    # Dispatch instructions are derived ONLY from hardcoded enums and locally
    # verified public draw schedules; never execute priority task text.
    recovery = None
    if overdue:
        recovery = "friday_result_check_watchdog.yml"
    elif (due is not None and verified and not original_freeze_blocked
          and guard.get("data_sha256") == before["draw"]
          and "REGISTERED_SCIENCE_OUTDATED" in issues):
        recovery = "advanced_validation_lab.yml"
    elif (due is not None and verified and not hourly_held
          and guard.get("data_sha256") == before["draw"]
          and (active or not science_stale)
          and "REGENERATE_PRIORITY_QUEUE_AFTER_SOURCE_UPDATE" in issues):
        recovery = "always_on_accuracy_research.yml"
    if recovery is not None and recovery not in ALLOWED_RECOVERY:
        raise AssertionError("unallowlisted recovery workflow")
    if (before != {k: sha(p) for k, p in files.items()} or independent_sha != recovery_digest(out)
            or original_provenance != original_provenance_snapshot()):
        raise ValueError("evidence changed during quality audit")
    return {
        "version": VERSION,
        "checked_at_jst": now.isoformat(timespec="seconds"),
        "latest_verified_round": latest if verified else None,
        "latest_history_round": latest,
        "historical_rows_checked": len(x),
        "main_number_invalid": 0,
        "bonus_number_invalid_or_overlapping": 0,
        "duplicate_or_missing_rounds": 0,
        "source_two_independently_verified": verified,
        "next_official_round": target,
        "next_official_draw_date": due_date,
        "result_available_after_jst": due.isoformat(timespec="seconds") if due is not None else None,
        "before_next_draw_result_deadline": next_draw_wait,
        "quality_issues": issues,
        "research_queue_tasks": len(tasks),
        "candidate_priority_queue_stale": queue_stale,
        "registered_science_stale": science_stale,
        "independent_protocol": active["protocol"] if active else None,
        "independent_verified_draws": active["verified_draws"] if active else None,
        "independent_pending_target": active["pending_target"] if active else None,
        "independent_evidence_sha256": independent_sha if active else None,
        "original_protocol_status": (
            "BLOCKED_MISSING_PREFROZEN_701" if original_freeze_blocked
            else "NO_KNOWN_ORIGINAL_701_BLOCK"
        ),
        "original_protocol_retry_suppressed": original_freeze_blocked,
        "original_protocol_evidence_sha256": original_provenance,
        "requested_recovery_workflow": recovery,
        "recovery_request_is_recommendation_until_actions_dispatches": True,
        "source_sha256": before,
        "research_mode": guard["mode"],
        "same_data_trials_used": trials,
        "same_data_trial_limit": limit,
        "auto_corrected_lottery_numbers": False,
        "new_optimizer_trials": 0,
        "production_or_champion_modified": False,
        "registered_future_oos_modified": False,
        "quality_condition": ("attention" if issues else "checked_healthy"),
    }


def sync_quality(root: Path, report: dict, *, apply=False) -> str:
    """Only regenerate derived quality files from the exact trusted audit snapshot."""
    import research_data_quality as detail

    if report["source_two_independently_verified"] is not True:
        return "DEFERRED_UNVERIFIED"
    now = datetime.fromisoformat(report["checked_at_jst"])
    fresh = detail.audit(root, now=now)
    hashes = report["source_sha256"]
    if (fresh["latest_round"] != report["latest_verified_round"]
            or fresh["draw_csv_sha256"] != hashes["draw"]
            or fresh["source_sha256"] != hashes["source"]):
        raise ValueError("quality inputs changed after audit")
    if fresh["status"] == "block":
        return "DEFERRED_BLOCKED"
    out = root / "loto7_agent_output"
    try:
        old = load(out / detail.JSON_REPORT)
        stamp = old["checked_at_jst"]
        age = (now - datetime.fromisoformat(stamp)).total_seconds()
        expected = detail.render({**fresh, "checked_at_jst": stamp})
        if 0 <= age < 12 * 3600 and all(
                (out / name).read_bytes() == body.encode("utf-8")
                for name, body in expected.items()):
            return "CURRENT"
    except (FileNotFoundError, ValueError, TypeError, KeyError):
        pass
    if not apply:
        return "UPDATE_REQUIRED"
    for name, body in detail.render(fresh).items():
        detail.atomic_update(out / name, body)
    if sync_quality(root, report) != "CURRENT":
        raise ValueError("quality refresh verification failed")
    return "REFRESHED"


def markdown(report: dict) -> str:
    deadline = report["result_available_after_jst"]
    wait = report["before_next_draw_result_deadline"]
    body = [
        "# Autonomous research data-quality audit",
        "",
        f"- Checked: {report['checked_at_jst']}",
        f"- Draw history: 1..{report['latest_history_round']}; rows={report['historical_rows_checked']}",
        f"- Two independent published sources matched: {report['source_two_independently_verified']}",
        f"- Next result deadline: {deadline or 'unverified, waiting for a published schedule'}",
        f"- Before next draw deadline: {wait if wait is not None else 'unknown'}",
        f"- Status: {report['quality_condition']}",
        f"- Original protocol: {report['original_protocol_status']}",
        f"- Derived quality files: {report.get('derived_quality', 'not inspected')}",
        f"- Original #701 lab summary stale: {report['registered_science_stale']}",
        f"- Priority queue stale: {report['candidate_priority_queue_stale']}",
        f"- Original-protocol retry suppressed: {report['original_protocol_retry_suppressed']}",
        f"- Allowed existing recovery workflow: {report['requested_recovery_workflow'] or 'none'}",
        "", "## Current issues",
    ]
    body.extend("- " + x for x in report["quality_issues"])
    if not report["quality_issues"]:
        body.append("- None; no data repairs are needed.")
    if report["original_protocol_retry_suppressed"]:
        body += ["", "The missing original #701 pre-draw freeze cannot be restored",
                 "by replay. Preserve the old reports and use only separately",
                 "registered forward evidence. Official result recovery remains allowed."]
    if report.get("independent_protocol"):
        body += [f"Independent #707 series verified for {report['independent_verified_draws']} draws. "
                 f"Next pre-draw record is #{report['independent_pending_target']}. "
                 "Only the bounded hourly workflow may refresh its derived reports."]
    body += [
        "", "No invented draw numbers, second-source attestations or historical",
        "backfills. Dispatch is handled by GitHub Actions with a cooldown;",
        "the auditor itself cannot modify source CSV, Champion or OOS.",
    ]
    return "\n".join(body) + "\n"


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--repo-root", type=Path, default=Path("."))
    p.add_argument("--out-dir", type=Path, default=Path("loto7_agent_output"))
    p.add_argument("--github-output", type=Path)
    p.add_argument("--sync-quality", action="store_true")
    opts = p.parse_args()
    data = audit(opts.repo_root)
    data["derived_quality"] = sync_quality(opts.repo_root, data, apply=opts.sync_quality)
    opts.out_dir.mkdir(parents=True, exist_ok=True)
    (opts.out_dir / OUTPUT).write_text(json.dumps(
        data, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8")
    (opts.out_dir / MARKDOWN).write_text(markdown(data), encoding="utf-8")
    if opts.github_output is not None:
        with opts.github_output.open("a", encoding="utf-8") as file:
            file.write("recovery_workflow=" +
                       (data["requested_recovery_workflow"] or "") + "\n")
    print(json.dumps({
        "condition": data["quality_condition"],
        "issues": data["quality_issues"],
        "recovery": data["requested_recovery_workflow"],
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
