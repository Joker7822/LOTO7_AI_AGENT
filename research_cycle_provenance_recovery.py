#!/usr/bin/env python3
"""Read-only recovery preflight for the hourly bounded research cycle.

Keep the original #701 lab closed if its first freeze was missed. The hourly
review may continue on the separately registered #707 stream after full replay.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path

from joint_set_v2_signal_oos_guard import validate_trusted_source
from priority_binding import recovery_digest

VERSION = "research-cycle-provenance-recovery-v1"
MODES = {"SEARCH", "VALIDATION_ONLY", "WAIT_FOR_NEW_DATA"}
BLOCKED = "BLOCKED_MISSING_PREFROZEN_701"
CONTINUATION = "independent_707_start"


def _read(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("invalid research health evidence object")
    return data


def missing_original_first_freeze(out: Path, latest_round: int) -> bool:
    """Do not call a permanently missed initial target a refreshable cache.

    This is a read-only status classification. No ledger is reconstructed;
    a new forward-registered experiment would require a distinct protocol.
    """
    if latest_round < 701:
        return False
    registration_path = out / "accuracy_extension_agent_registration.json"
    state_path = out / "accuracy_extension_agent_state.json"
    if not registration_path.is_file() or not state_path.is_file():
        return False
    registration = _read(registration_path)
    state = _read(state_path)
    if registration.get("start_target_round") != 701:
        return False
    return (
        state.get("trusted_draws") == 0
        and state.get("current_target_round") is None
        and not (out / "accuracy_extension_agent_freezes.jsonl").is_file()
        and not (out / "accuracy_extension_agent_registry.json").is_file()
    )


def independent_evidence(root: Path, source: dict, latest: int, digest: str) -> dict:
    """Replay the sealed series and verify the unchanged historical method."""
    import advanced_validation_lab as lab
    from research.accuracy_extension_recovery import FIRST, audit

    out = root / "loto7_agent_output"
    before = recovery_digest(out)
    stats, pending = audit(root, include_series=True)
    if (FIRST != 707 or stats["legacy_status"] != BLOCKED
            or stats["latest"] != latest or stats["status"] != "WAITING_FOR_RESULT"
            or stats["pending_target"] != latest + 1 or pending["target"] != latest + 1
            or not 0 < stats["verified_draws"] == latest - FIRST + 1
            or stats["research_only"] is not True or stats["production_promotion"] is not False
            or stats["threshold"] != lab.E_THRESHOLD):
        raise ValueError("independent recovery is not current")
    schedule = source.get("sources", {}).get("official_schedule", {})
    if (schedule.get("round") != pending["target"]
            or schedule.get("date") != pending["draw_date"] or "status" in schedule):
        raise ValueError("pending freeze and official schedule disagree")
    lab_reg = _read(out / lab.REG)
    fixed = lab.manifest(root, _read(out / lab.candidate.REG))
    if (lab_reg.get("version") != lab.VERSION or lab_reg.get("algorithm_manifest") != fixed
            or lab_reg.get("promotion_role") != "read_only_diagnostic"
            or lab_reg.get("registered_when_latest_round", 701) >= 701):
        raise ValueError("historical method registration changed")
    if before != recovery_digest(out) or hashlib.sha256((root / "loto7.csv").read_bytes()).hexdigest() != digest:
        raise ValueError("research inputs changed during audit")
    return dict(stats, protocol=CONTINUATION, first_target=FIRST, pending_date=pending["draw_date"],
                draw_sha256=digest, recovery_sha256=before, lab_manifest_sha256=fixed["manifest_sha256"])


def check(root: Path) -> dict:
    root = root.resolve()
    out = root / "loto7_agent_output"
    csv = root / "loto7.csv"
    report = out / "source_validation.json"
    digest = hashlib.sha256(csv.read_bytes()).hexdigest()
    trust = validate_trusted_source(csv, report)
    guard = _read(out / "research_cycle_guard.json")
    science = _read(out / "advanced_validation_lab_summary.json")
    source = _read(report)
    mode = guard.get("mode")
    if mode not in MODES:
        raise ValueError("unknown research-budget mode; refuse to resume")
    rounds = source.get("latest", {}).get("round")
    if type(rounds) is not int or rounds < 1 or trust.get("round") != rounds:
        raise ValueError("latest result round mismatch in source report")
    trusted = trust.get("trusted") is True
    # The source CSV itself is NOT enough: its separately recorded SHA and
    # real two-result-source proof must agree. No unverified experiment runs.
    source_sha = source.get("verification_provenance", {}).get("draw_csv_sha256")
    missing = missing_original_first_freeze(out, rounds)
    independent = None
    reason = None
    if not trusted or source_sha != digest:
        state = "WAIT_FOR_INDEPENDENT_SOURCE"
    elif guard.get("data_sha256") != digest:
        state = "WAIT_FOR_RESEARCH_GUARD"
    elif missing:
        state = BLOCKED
        if rounds >= 707:
            try:
                used = guard.get("signal_trials_this_data")
                limit = guard.get("max_signal_trials_per_data")
                if (not trust.get("secondary") or guard.get("search_enabled") is not (mode == "SEARCH")
                        or type(used) is not int or type(limit) is not int or not 0 <= used <= limit <= 800
                        or limit == 0):
                    raise ValueError("independent source or bounded budget missing")
                independent = independent_evidence(root, source, rounds, digest)
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError) as exc:
                reason = str(exc)[:180]
            else:
                state = "READY_FOR_BOUNDED_RESEARCH"
    elif rounds >= 707 and (out / "science_recovery_v2_initial.json").exists():
        # A changed legacy ledger cannot silently switch a recovered repository back to v1.
        state = "INVALID_SCIENTIFIC_REVIEW"
    elif science.get("historical_data_sha256") != digest:
        state = "REFRESH_REGISTERED_SCIENCE"
    elif science.get("source_code_frozen") is not True or (
            science.get("automatic_model_selection") is not False or
            science.get("production_changed") is not False or
            science.get("champion_changed") is not False or
            science.get("registered_existing_shadows_changed") is not False):
        state = "INVALID_SCIENTIFIC_REVIEW"
    else:
        state = "READY_FOR_BOUNDED_RESEARCH"
    return {
        "version": VERSION,
        "status": state,
        "latest_resolved_round": rounds,
        "source_trusted": trusted and source_sha == digest,
        "draw_csv_sha256": digest,
        "guard_data_sha256": guard.get("data_sha256"),
        "science_data_sha256": science.get("historical_data_sha256"),
        "research_mode": mode,
        "trial_budget_used": guard.get("signal_trials_this_data"),
        "trial_budget_limit": guard.get("max_signal_trials_per_data"),
        "new_optimizer_trials_authorized": False,
        "registered_26_draw_state_modified": False,
        "production_champion_modified": False,
        "hourly_ledger_can_advance": state == "READY_FOR_BOUNDED_RESEARCH",
        "needs_registered_lab_refresh": state == "REFRESH_REGISTERED_SCIENCE",
        "original_protocol_status": BLOCKED if missing else state,
        "irrecoverable_original_701_inference": missing,
        "new_forward_registration_requires_separate_protocol": missing,
        "continuation": independent,
        "continuation_issue": reason,
        "expected_wait": (mode == "WAIT_FOR_NEW_DATA"),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, default=Path("."))
    parser.add_argument("--github-output", type=Path)
    args = parser.parse_args()
    result = check(args.repo_root)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    if args.github_output:
        with args.github_output.open("a", encoding="utf-8") as stream:
            stream.write("ready=" + ("true" if result["hourly_ledger_can_advance"] else "false") + "\n")
            # The original lab consumes status to guard its v1-only writer.
            # Hourly jobs use ready and check the current checkout again.
            stream.write("status=" + result["original_protocol_status"] + "\n")
            stream.write("research_status=" + result["status"] + "\n")
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as stream:
            stream.write("## Research cycle science provenance\n\n")
            stream.write(f"- State: **{result['status']}**\n")
            if result["continuation"]:
                active = result["continuation"]
                stream.write(f"- Original #701 closed. Independent #707 series: **{active['verified_draws']}** verified, next **#{active['pending_target']}**.\n")
            stream.write(f"- Independently verified draw: **#{result['latest_resolved_round']}**\n")
            stream.write(f"- Mode: **{result['research_mode']}**, trials {result['trial_budget_used']}/{result['trial_budget_limit']}\n")
            stream.write(f"- Registered science summary matches draw SHA: **{result['science_data_sha256'] == result['draw_csv_sha256']}**\n")
            stream.write("- No Production, historical lottery results, Champion or prospective evidence changed.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
