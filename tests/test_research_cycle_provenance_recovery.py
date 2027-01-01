"""Research-cycle freshness recovers only after exact trusted scientific provenance."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path

import pytest

import research_cycle_provenance_recovery as recovery


@pytest.fixture
def project(tmp_path, monkeypatch):
    out = tmp_path / "loto7_agent_output"
    out.mkdir()
    draw = tmp_path / "loto7.csv"
    draw.write_text("immutable draw bytes", encoding="utf-8")
    sha = hashlib.sha256(draw.read_bytes()).hexdigest()
    records = {
        "source_validation.json": {
            "latest": {"round": 700},
            "verification": "verified_two_result_sources",
            "verification_provenance": {"draw_csv_sha256": sha},
        },
        "research_cycle_guard.json": {
            "mode": "WAIT_FOR_NEW_DATA", "data_sha256": sha,
            "signal_trials_this_data": 800,
            "max_signal_trials_per_data": 800,
        },
        "advanced_validation_lab_summary.json": {
            "historical_data_sha256": "a"*64,
            "source_code_frozen": True,
            "automatic_model_selection": False,
            "production_changed": False,
            "champion_changed": False,
            "registered_existing_shadows_changed": False,
        },
    }
    for name, value in records.items():
        (out / name).write_text(json.dumps(value), encoding="utf-8")
    monkeypatch.setattr(
        recovery, "validate_trusted_source",
        lambda *_: {"round": 700, "trusted": True}
    )
    return tmp_path, records, sha


def modify(root, name, mutate):
    path = root / "loto7_agent_output" / name
    obj = json.loads(path.read_text(encoding="utf-8"))
    mutate(obj)
    path.write_text(json.dumps(obj), encoding="utf-8")


def test_actual_current_repository_is_in_scientific_catchup_state():
    root = Path(__file__).resolve().parents[1]
    current = recovery.check(root)
    # A live repository may have received the registered lab's catchup
    # between CI runs, so both states are legitimate; the guard is NEVER
    # allowed to authorize a new same-SHA optimizer search.
    assert current["latest_resolved_round"] >= 699
    assert current["status"] in {
        "WAIT_FOR_INDEPENDENT_SOURCE", "WAIT_FOR_RESEARCH_GUARD",
        "REFRESH_REGISTERED_SCIENCE", "READY_FOR_BOUNDED_RESEARCH",
        "BLOCKED_MISSING_PREFROZEN_701"
    }
    if not current["source_trusted"]:
        assert not current["hourly_ledger_can_advance"]
    assert current["new_optimizer_trials_authorized"] is False
    assert current["production_champion_modified"] is False
    assert current["registered_26_draw_state_modified"] is False


def test_real_sha_lag_requests_only_registered_science_refresh(project):
    root, _, sha = project
    p = recovery.check(root)
    assert p["status"] == "REFRESH_REGISTERED_SCIENCE"
    assert p["draw_csv_sha256"] == sha
    assert p["source_trusted"]
    assert p["needs_registered_lab_refresh"]
    assert p["expected_wait"]
    assert not p["hourly_ledger_can_advance"]
    assert p["trial_budget_used"] == p["trial_budget_limit"] == 800
    assert not p["new_optimizer_trials_authorized"]


def test_after_registered_science_rebuild_research_ledger_can_resume(project):
    root, _, sha = project
    modify(root, "advanced_validation_lab_summary.json",
           lambda obj: obj.update(historical_data_sha256=sha))
    result = recovery.check(root)
    assert result["status"] == "READY_FOR_BOUNDED_RESEARCH"
    assert result["hourly_ledger_can_advance"]
    assert result["research_mode"] == "WAIT_FOR_NEW_DATA"
    assert result["expected_wait"]
    assert not result["new_optimizer_trials_authorized"]


def test_bad_source_sha_remains_blocked_even_when_science_is_fresh(project):
    root, _, sha = project
    modify(root, "advanced_validation_lab_summary.json",
           lambda obj: obj.update(historical_data_sha256=sha))
    modify(root, "source_validation.json",
           lambda obj: obj["verification_provenance"].update(draw_csv_sha256="b"*64))
    p = recovery.check(root)
    assert p["status"] == "WAIT_FOR_INDEPENDENT_SOURCE"
    assert not p["hourly_ledger_can_advance"]


def test_source_checker_does_not_convert_untrusted_round_to_ready(project, monkeypatch):
    root, _, sha = project
    modify(root, "advanced_validation_lab_summary.json",
           lambda obj: obj.update(historical_data_sha256=sha))
    monkeypatch.setattr(recovery, "validate_trusted_source",
                        lambda *_: {"round": 700, "trusted": False})
    p = recovery.check(root)
    assert p["status"] == "WAIT_FOR_INDEPENDENT_SOURCE"
    assert not p["source_trusted"]


def test_current_guard_sha_mismatch_cannot_resume_model_trials(project):
    root, _, sha = project
    modify(root, "advanced_validation_lab_summary.json",
           lambda obj: obj.update(historical_data_sha256=sha))
    modify(root, "research_cycle_guard.json",
           lambda obj: obj.update(data_sha256="f"*64))
    p = recovery.check(root)
    assert p["status"] == "WAIT_FOR_RESEARCH_GUARD"
    assert not p["hourly_ledger_can_advance"]


@pytest.mark.parametrize("forgery", [
    {"automatic_model_selection": True},
    {"production_changed": True},
    {"champion_changed": True},
    {"registered_existing_shadows_changed": True},
    {"source_code_frozen": False},
])
def test_science_must_remain_nonpromoting_and_sha_locked(project, forgery):
    root, _, sha = project
    modify(root, "advanced_validation_lab_summary.json",
           lambda obj: obj.update(historical_data_sha256=sha, **forgery))
    p = recovery.check(root)
    assert p["status"] == "INVALID_SCIENTIFIC_REVIEW"
    assert not p["hourly_ledger_can_advance"]


def test_unknown_optimizer_mode_fails_closed(project):
    root, _, _ = project
    modify(root, "research_cycle_guard.json", lambda x: x.update(mode="UNLIMITED_SEARCH"))
    with pytest.raises(ValueError, match="unknown research-budget mode"):
        recovery.check(root)


def test_round_mismatch_refused(project, monkeypatch):
    root, _, _ = project
    monkeypatch.setattr(recovery, "validate_trusted_source",
                        lambda *_: {"round": 699, "trusted": True})
    with pytest.raises(ValueError, match="round mismatch"):
        recovery.check(root)


def test_preflight_does_not_mutate_research_or_frozen_files(project):
    root, _, _ = project
    originals = {p: hashlib.sha256(p.read_bytes()).hexdigest()
                 for p in root.rglob("*") if p.is_file()}
    recovery.check(root)
    assert originals == {p: hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in root.rglob("*") if p.is_file()}


def test_workflows_have_fast_recovery_event_and_no_budget_reset():
    root = Path(__file__).resolve().parents[1]
    hourly = (root / ".github/workflows/always_on_accuracy_research.yml").read_text()
    lab = (root / ".github/workflows/advanced_validation_lab.yml").read_text()
    assert "workflow_run:" in hourly
    assert 'workflows: ["Advanced Statistical Validation Lab", "Accuracy Extension Prospective Research"]' in hourly
    assert "github.event.workflow_run.conclusion == 'success'" in hourly
    assert "research_cycle_provenance_recovery.py" in hourly
    assert "advanced_validation_lab_summary.json" in hourly
    assert 'cron: "37 */3 * * *"' in lab
    assert "python advanced_validation_lab.py --repo-root . --out-dir loto7_agent_output" in lab
    assert "git add --" in lab
    assert "advanced_validation_lab_summary.json" in lab
    assert "steps.provenance.outputs.status != 'BLOCKED_MISSING_PREFROZEN_701'" in lab
    assert "git diff --exit-code -- loto7.csv loto7_agent_output/" in lab
    assert "model_champion.json" not in lab
    assert "rewrite_locked_future_forecasts" not in lab


def test_missing_original_701_freeze_is_not_a_refreshable_science_cache(project, monkeypatch):
    root, _, sha = project
    monkeypatch.setattr(
        recovery, "validate_trusted_source",
        lambda *_: {"round": 701, "trusted": True}
    )
    out = root / "loto7_agent_output"
    modify(root, "source_validation.json",
           lambda report: report["latest"].update(round=701))
    (out / "accuracy_extension_agent_registration.json").write_text(
        json.dumps({"start_target_round": 701}), encoding="utf-8"
    )
    (out / "accuracy_extension_agent_state.json").write_text(
        json.dumps({"trusted_draws": 0, "current_target_round": None}),
        encoding="utf-8"
    )
    report = recovery.check(root)
    assert report["draw_csv_sha256"] == sha
    assert report["status"] == "BLOCKED_MISSING_PREFROZEN_701"
    assert report["irrecoverable_original_701_inference"]
    assert report["new_forward_registration_requires_separate_protocol"]
    assert not report["needs_registered_lab_refresh"]
    assert not report["hourly_ledger_can_advance"]
    assert not report["new_optimizer_trials_authorized"]
    assert not (out / "accuracy_extension_agent_freezes.jsonl").exists()

    # Even a fresh scientific cache hash alone cannot authorize a made-up
    # future score. The underlying registered laboratory separately audits
    # the original, immutable freeze ledger before scientific inference.
    modify(root, "advanced_validation_lab_summary.json",
           lambda summary: summary.update(historical_data_sha256=sha))
    forged_fresh = recovery.check(root)
    assert forged_fresh["status"] == "BLOCKED_MISSING_PREFROZEN_701"
    assert not forged_fresh["hourly_ledger_can_advance"]


@pytest.fixture
def independent_project(tmp_path):
    """Replay the first archived #707 receipt, independent of the current draw."""
    import accuracy_extension_agent as candidate
    import always_on_accuracy_agent as hourly

    repo = Path(__file__).resolve().parents[1]
    history = Path(os.getenv("LOTO7_REGRESSION_HISTORY_ROOT", repo))
    src = history / "loto7_agent_output"
    if not (src / "science_recovery_v2_708.json").exists():
        pytest.skip("checkout predates independent #707 receipt")
    out = tmp_path / "loto7_agent_output"
    out.mkdir()
    for name in [*candidate.FILES_LOCKED, "advanced_validation_lab.py"]:
        shutil.copyfile(repo / name, tmp_path / name)
    for name in {*hourly.FILES.values(), candidate.REG, "advanced_validation_lab_registration.json",
                 "science_recovery_v2_initial.json", "science_recovery_v2_708.json"}:
        shutil.copyfile(src / name, out / name)
    receipt = json.loads((out / "science_recovery_v2_708.json").read_text())
    (out / "source_validation.json").write_bytes(receipt["source_report_json"].encode())
    csv = b"".join((history / "loto7.csv").read_bytes().splitlines(keepends=True)[:708])
    (tmp_path / "loto7.csv").write_bytes(csv)
    modify(tmp_path, hourly.FILES["budget"], lambda r: r.update(
        data_sha256=hashlib.sha256(csv).hexdigest(), mode="WAIT_FOR_NEW_DATA",
        signal_trials_this_data=600, max_signal_trials_per_data=800, search_enabled=False))
    for key in ("v2", "adaptive"):
        modify(tmp_path, hourly.FILES[key],
               lambda r: r.update(graded_rounds=list(range(701, 708)), trusted_draws=7))
    modify(tmp_path, hourly.FILES["portfolio"], lambda r: r.update(
        graded_rounds=list(range(693, 708)), all_draws=15, trusted_draws=14))
    return tmp_path


def test_independent_replay_keeps_original_grade_empty(independent_project, monkeypatch):
    import advanced_validation_lab as lab
    import always_on_accuracy_agent as hourly

    root = independent_project
    out = root / "loto7_agent_output"
    before = {p: p.read_bytes() for p in out.iterdir()}
    proof = recovery.check(root)
    assert proof["status"] == "READY_FOR_BOUNDED_RESEARCH"
    assert proof["original_protocol_status"] == recovery.BLOCKED
    assert not proof["needs_registered_lab_refresh"] and not proof["new_optimizer_trials_authorized"]
    active = proof["continuation"]
    assert active["pending_target"] == 708 and active["verified_draws"] == 1
    assert active["series"] == [{"round": 707, "e_value": active["current_e_value"]}]
    assert active["production_promotion"] is False
    calls = []
    monkeypatch.setattr(lab, "historical_research", lambda x: calls.append(len(x)) or {"round_end": len(x)})
    for _ in range(2):
        state = hourly.run(root, fetcher=lambda *_: [])
        assert state["status"] == "active_bounded_research"
        assert state["future_verified_counts"]["fifth_expert"] == 0
        assert state["future_verified_counts"]["fifth_expert_recovery"] == 1
        assert state["continuation"]["historical_exploratory"]["round_end"] == 707
        assert state["same_data_trials"] == 600 and not state["promotion_authorized"]
    assert calls == [707]
    state["continuation"]["historical_exploratory"]["round_end"] = 706
    assert hourly.verified_continuation(state, hourly.read_chain(out / hourly.LEDGER), active) is None
    assert all(p.read_bytes() == raw for p, raw in before.items())
    assert {p.name for p in out.iterdir() if p not in before} == {hourly.STATE, hourly.LEDGER, hourly.REPORT}


def test_hourly_ready_never_reenables_original_writer(independent_project, monkeypatch):
    import sys
    output = independent_project / "outputs"
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    monkeypatch.setattr(sys, "argv", ["preflight", "--repo-root", str(independent_project),
                                     "--github-output", str(output)])
    assert recovery.main() == 0
    assert dict(line.split("=", 1) for line in output.read_text().splitlines()) == {
        "ready": "true", "research_status": "READY_FOR_BOUNDED_RESEARCH", "status": recovery.BLOCKED,
    }


def test_independent_review_health_public_scores_and_repair(independent_project, monkeypatch):
    from datetime import datetime
    import advanced_validation_lab as lab
    import always_on_accuracy_agent as hourly
    import dashboard_status_snapshot as dashboard
    import research_data_quality_auto as quality
    import research_health_monitor as health

    root = independent_project
    out = root / "loto7_agent_output"
    now = datetime.fromisoformat("2026-12-16T07:00:00+09:00")
    active = recovery.check(root)["continuation"]
    monkeypatch.setattr(lab, "historical_research", lambda x: {
        "round_start": 648, "round_end": 707, "rounds": 60,
        "scope": "reused_history_exploratory_not_independent_evidence",
        "matched_full_budget_fair_draws": {"worlds": 32}})
    bibliography = out / "research_verified_publications.json"
    bibliography.write_text("{}")
    queue = out / "research_autonomy_priority_queue.json"
    queue.write_text(json.dumps({
        "version": "research-priority-orchestrator-v1", "draw_history_sha256": active["draw_sha256"],
        "latest_source_round": 707, "tasks": [],
        "authority": {"scope": "audited_advisory_queue_only", "production_or_champion_update": False,
                      "workflows_dispatched": False},
        "input_evidence_sha256": {"source": quality.sha(out / "source_validation.json"),
                                  "bibliography": quality.sha(bibliography),
                                  "recovery": active["recovery_sha256"]}}))
    assert quality.audit(root, now=now)["requested_recovery_workflow"] == "always_on_accuracy_research.yml"
    hourly.run(root, now=now, fetcher=lambda *_: [])
    qa = quality.audit(root, now=now)
    assert qa["original_protocol_retry_suppressed"] and qa["quality_condition"] == "checked_healthy"
    assert qa["requested_recovery_workflow"] is None and qa["independent_verified_draws"] == 1
    workers = health.collect(root, {}, now)["workers"]
    assert workers["advanced_lab"]["science"]["status"] == "HISTORICAL_ONLY"
    assert workers["advanced_lab"]["artifact"]["status"] == "CURRENT"
    assert workers["accuracy_extension"]["safety"]["legacy"] == recovery.BLOCKED
    public, _ = dashboard.scientific_research_projection(root, out)
    assert public["candidate_protocol"] == recovery.CONTINUATION
    assert public["future_e_series"] == active["series"] and public["pending_target"] == 708
    assert public["promotion_eligible"] is False and "inclusion" not in json.dumps(public)
    modify(root, hourly.STATE, lambda s: s["continuation"]["forward"].update(current_e_value=100))
    assert dashboard.scientific_research_projection(root, out)[0]["future_draws"] is None
    assert quality.audit(root, now=now)["requested_recovery_workflow"] == "always_on_accuracy_research.yml"
    (out / "science_recovery_v2_708.json").unlink()
    assert quality.audit(root, now=now)["requested_recovery_workflow"] is None


@pytest.mark.parametrize("failure", ["ungraded", "tamper", "schedule", "code", "budget", "grade"])
def test_independent_replay_fail_closed(independent_project, failure):
    import always_on_accuracy_agent as hourly

    root = independent_project
    out = root / "loto7_agent_output"
    receipt = out / "science_recovery_v2_708.json"
    if failure == "ungraded":
        receipt.unlink()
    elif failure == "tamper":
        modify(root, receipt.name, lambda r: r["grade"].update(target=701))
    elif failure == "schedule":
        modify(root, "source_validation.json", lambda r: r["sources"]["official_schedule"].update(date="2026-12-25"))
    elif failure == "code":
        (root / "advanced_validation_lab.py").write_text("changed")
    elif failure == "budget":
        modify(root, hourly.FILES["budget"], lambda r: r.update(signal_trials_this_data=801))
    else:
        (out / "accuracy_extension_agent_grades.jsonl").write_text("{}\n")
    proof = recovery.check(root)
    assert not proof["hourly_ledger_can_advance"] and proof["continuation"] is None
    assert not proof["needs_registered_lab_refresh"]
    with pytest.raises(ValueError):
        hourly.run(root, fetcher=lambda *_: [])
    assert not (out / hourly.LEDGER).exists()
