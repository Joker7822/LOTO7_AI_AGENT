"""Role-council integration and mutation-permission regression tests.

All mutation tests operate on isolated copies of repository evidence, never on
registered Future-OOS, Champion, production outputs or actual history.
"""
import json
import shutil
from datetime import datetime, timezone, timedelta
from pathlib import Path

import pytest

import agent_role_council as council


JST = timezone(timedelta(hours=9))
# Anchor the fixture clock to the actual checked-in source snapshot. A static
# time before the source checked_at timestamp incorrectly triggers a clock block.
NOW = datetime.fromisoformat(json.loads(
    Path("loto7_agent_output/source_validation.json").read_text(encoding="utf-8")
)["checked_at_jst"]) + timedelta(minutes=5)
OUT = [
    "source_validation.json", "model_champion.json", "shadow_registry.json",
    "future_holdout_state.json", "future_holdout_registry.json",
    "formal_challenger_state.json", "joint_set_v2_signal_oos_registration.json",
    "joint_set_v2_signal_oos_state.json", "joint_set_v2_conversion_audit_summary.json",
    "research_cycle_guard.json", "weekly_production_prediction_state.json",
]
CODE = ["pair_context_v2.py", "joint_set_v2_signal_oos.py", "joint_set_v2_model.py", "joint_set_v2_research.py"]


@pytest.fixture()
def root(tmp_path):
    out = tmp_path / "loto7_agent_output"
    out.mkdir()
    repository = Path(".")
    for file in CODE + ["loto7.csv"]:
        shutil.copyfile(repository / file, tmp_path / file)
    for file in OUT:
        shutil.copyfile(repository / "loto7_agent_output" / file, out / file)
    return tmp_path


def rewrite(path, mutate):
    obj = json.loads(path.read_text(encoding="utf-8"))
    mutate(obj)
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


def set_verified_source_fixture(root):
    """Simulate a verified second-source record only in the isolated test tree.

    Never relabel the live degraded source report or registered Future-OOS.
    The real latest CSV and published-number fields remain unchanged.
    """
    path = root / "loto7_agent_output" / "source_validation.json"

    def verify(report):
        report["status"] = "ok"
        report["verification"] = "verified_two_result_sources"
        # A separate matching source *record* is mandatory under the existing
        # trusted-source guard; creating this is only a synthetic unit fixture.
        report.setdefault("sources", {})["rakuten_bank"] = dict(report["latest"])

    rewrite(path, verify)


def test_role_council_preserves_current_registered_evidence(root):
    report = council.evaluate(root, NOW)
    assert tuple(report["roles"]) == council.ROLES
    assert report["overall"] == "watch"  # Existing 7/26 holdout, current 699.
    assert report["latest_resolved_round"] == 699
    source = json.loads(
        (root / "loto7_agent_output" / "source_validation.json").read_text(encoding="utf-8")
    )
    expected_trust = (
        source["status"] == "ok"
        and source["verification"] == "verified_two_result_sources"
    )
    # A current one-source/degraded report is WATCH, not falsely trusted.
    assert report["roles"]["data_steward"]["status"] == (
        "ok" if expected_trust else "watch"
    )
    if not expected_trust:
        assert "RESULT_NOT_TWO_SOURCE_VERIFIED" in [
            f["code"] for f in report["roles"]["data_steward"]["findings"]
        ]
    assert report["roles"]["prospective_signal_custodian"]["status"] == "ok"
    assert report["roles"]["oos_risk_officer"]["status"] == "watch"
    assert report["roles"]["release_operations"]["status"] == "ok"
    assert report["governance"]["authority"] == "read_only_advisory"
    assert report["governance"]["auto_actions_taken"] == []
    assert not any(report["governance"]["permissions"][key] for key in (
        "freeze_or_backfill", "grade_prospective_outcomes", "update_model_or_signal",
        "publish_production_tickets", "promote_champion",
    ))
    assert report["input_snapshot_sha256"] == council.evaluate(root, NOW)["input_snapshot_sha256"]


def test_status_only_writes_two_advisory_files(root, tmp_path):
    dest = tmp_path / "report-only"
    before = {
        p.relative_to(root): p.read_bytes()
        for p in root.rglob("*") if p.is_file()
    }
    result = council.run(root, dest, NOW)
    assert result["overall"] == "watch"
    assert sorted(x.name for x in dest.iterdir()) == [
        "agent_role_council_report.md", "agent_role_council_summary.json",
    ]
    for path, content in before.items():
        assert (root / path).read_bytes() == content
    assert "Read-only" in (dest / "agent_role_council_report.md").read_text()


def test_source_number_conflict_blocks_only_governed_role(root):
    # A *trusted* result must match the CSV and independently matching source.
    # Without this setup, the real degraded report must remain merely WATCH.
    set_verified_source_fixture(root)
    # Trusted draw numbers can still have a separate numerical WATCH: an int8
    # pair-context overflow is not evidence that the two source records disagree.
    trusted_role = council.evaluate(root, NOW)["roles"]["data_steward"]
    assert any(x["code"] == "TRUSTED_RESULT_EXACT_MATCH" for x in trusted_role["findings"])
    path = root / "loto7_agent_output" / "source_validation.json"
    rewrite(path, lambda s: s["latest"].update(main=[1, 2, 3, 4, 5, 6, 7]))
    result = council.evaluate(root, NOW)
    assert result["roles"]["data_steward"]["status"] == "block"
    assert result["overall"] == "block"
    assert result["roles"]["oos_risk_officer"]["status"] == "watch"
    assert result["handoff_tasks"][0]["owner"] == "data_steward"
    assert result["handoff_tasks"][0]["autonomous_production_write_allowed"] is False




def test_degraded_single_source_never_pretends_to_verify_conflicting_numbers(root):
    path = root / "loto7_agent_output" / "source_validation.json"

    def degrade_and_conflict(report):
        report["status"] = "degraded"
        report["verification"] = "degraded_single_result_source"
        report["latest"]["main"] = [1, 2, 3, 4, 5, 6, 7]

    rewrite(path, degrade_and_conflict)
    role = council.evaluate(root, NOW)["roles"]["data_steward"]
    assert role["status"] == "watch"
    assert role["findings"][0]["code"] == "RESULT_NOT_TWO_SOURCE_VERIFIED"


def test_trusted_result_with_mismatched_secondary_source_blocks(root):
    set_verified_source_fixture(root)
    path = root / "loto7_agent_output" / "source_validation.json"
    rewrite(path, lambda s: s["sources"]["rakuten_bank"].update(
        main=[1, 2, 3, 4, 5, 6, 7]
    ))
    role = council.evaluate(root, NOW)["roles"]["data_steward"]
    assert role["status"] == "block"
    assert role["findings"][0]["code"] == "DATA_INTEGRITY_BLOCK"


def test_registered_model_sha_drift_fails_closed(root):
    path = root / "joint_set_v2_model.py"
    path.write_text(path.read_text() + "\n# unauthorized drift\n")
    result = council.evaluate(root, NOW)
    assert result["roles"]["prospective_signal_custodian"]["status"] == "block"
    assert "PROSPECTIVE_LOCK_BLOCK" in [
        x["code"] for x in result["roles"]["prospective_signal_custodian"]["findings"]
    ]


def test_research_cannot_relabel_reused_history_as_promotable(root):
    path = root / "loto7_agent_output" / "joint_set_v2_conversion_audit_summary.json"
    rewrite(path, lambda obj: obj.update(independent_evidence=True, promotion_eligible=True))
    assert council.evaluate(root, NOW)["roles"]["research_skeptic"]["status"] == "block"


def test_missing_post_result_first_freeze_fails_closed(root):
    csv_path = root / "loto7.csv"
    with csv_path.open("a", encoding="utf-8") as f:
        f.write("\n2026-10-23,01 02 03 04 05 06 07,08 09,第700回,,,,,,,,,,,,\n")
        f.write("2026-10-30,01 02 03 04 05 06 07,08 09,第701回,,,,,,,,,,,,\n")
    role = council.prospective_signal_custodian(root, root / "loto7_agent_output", 701, False)
    assert role["status"] == "block"
    assert "missing mandatory prospective" in role["findings"][0]["evidence"]


def test_700_verified_prefix_without_701_freeze_creates_watch_handoff(root):
    role = council.prospective_signal_custodian(root, root / "loto7_agent_output", 700, True)
    assert role["status"] == "watch"
    assert role["findings"][-1]["code"] == "FREEZE_701_NOW"


def test_holdout_candidate_lock_mismatch_blocks(root):
    path = root / "loto7_agent_output" / "future_holdout_state.json"
    rewrite(path, lambda obj: obj.update(locked_candidate_version="switched-after-registered"))
    assert council.evaluate(root, NOW)["roles"]["oos_risk_officer"]["status"] == "block"


def test_no_retroactive_production_after_public_result_deadline(root):
    # Current Production already issued target 700 before the deadline. Recreate
    # the missing-publication failure ONLY inside this disposable fixture.
    path = root / "loto7_agent_output" / "weekly_production_prediction_state.json"
    rewrite(path, lambda obj: obj.update(published=False))
    deadline = datetime(2026, 10, 23, 20, 5, tzinfo=JST)
    role = council.release_operations(root / "loto7_agent_output", 699, deadline)
    assert role["status"] == "block"
    assert role["findings"][0]["code"] == "PRODUCTION_DEADLINE_PASSED"


def test_issued_production_still_passes_release_guard_after_draw(root):
    deadline = datetime(2026, 10, 23, 20, 5, tzinfo=JST)
    role = council.release_operations(root / "loto7_agent_output", 699, deadline)
    assert role["status"] == "ok"
    assert role["findings"][0]["code"] == "RELEASE_SCHEDULE_GUARD"


def test_missing_required_source_is_block_not_implicit_permission(root):
    (root / "loto7_agent_output" / "source_validation.json").unlink()
    role = council.data_steward(root, root / "loto7_agent_output", NOW)
    assert role["status"] == "block"


def test_pair_context_overflow_diagnostic_is_exact_and_non_mutating(root):
    import numpy as np

    short = np.zeros((127, 37), dtype=np.int8)
    short[:, :7] = 1
    assert council.pair_context_overflow_count(short) == 0
    wrapped = np.vstack((short, short[0]))
    # All ordered pairs in the 7x7 constant-number block wrap at 128.
    assert council.pair_context_overflow_count(wrapped) == 49
    assert council.pair_context_overflow_count(wrapped.astype(np.int64)) == 0

    out = root / "loto7_agent_output"
    report_path = out / "source_validation.json"
    before = report_path.read_bytes()
    role = council.data_steward(root, out, NOW)
    finding = [x for x in role["findings"] if x["code"] == "PAIR_CONTEXT_INT8_OVERFLOW"]
    assert len(finding) == 1
    assert finding[0]["level"] == "watch"
    assert "corrupted_cooccurrence_cells=" in finding[0]["evidence"]
    assert role["status"] == "watch"
    assert report_path.read_bytes() == before


def test_repaired_pair_context_kernel_failure_blocks_source_governance(root, monkeypatch):
    import numpy as np

    # Even if the old int8 issue is known, a regression in the independently
    # checked int64 candidate must never be presented as source-health OK.
    monkeypatch.setattr(council, "checked_cooccurrence",
                        lambda _x: np.zeros((37, 37), dtype=np.int8))
    role = council.data_steward(root, root / "loto7_agent_output", NOW)
    assert role["status"] == "block"
    assert role["findings"][0]["code"] == "DATA_INTEGRITY_BLOCK"


def test_exhausted_search_budget_is_enforced_without_wiping_history(root):
    path = root / "loto7_agent_output" / "research_cycle_guard.json"
    state = json.loads(path.read_text(encoding="utf-8"))
    state.update(
        signal_trials_this_data=800, max_signal_trials_per_data=800,
        mode="VALIDATION_ONLY", search_enabled=False,
    )
    path.write_text(json.dumps(state), encoding="utf-8")
    result = council.research_skeptic(root / "loto7_agent_output")
    assert result["status"] == "ok"
    assert any(f["code"] == "RESEARCH_TRIAL_LIMIT_ENFORCED" for f in result["findings"])
    assert not any(f["code"] == "RESEARCH_TRIAL_LIMIT_APPROACHING" for f in result["findings"])

    state["search_enabled"] = True
    path.write_text(json.dumps(state), encoding="utf-8")
    result = council.research_skeptic(root / "loto7_agent_output")
    assert result["status"] == "block"
    assert result["findings"][0]["code"] == "RESEARCH_EVIDENCE_BOUNDARY_BLOCK"


def test_pair_context_v2_report_requires_matching_data_and_implementation(root):
    import pair_context_v2 as pc
    out = root / "loto7_agent_output"
    csv = root / "loto7.csv"
    # The historical audit is generated only in a disposable test fixture.
    report = pc.diagnostics(csv, last_n=3)
    (out / "pair_context_v2_validation.json").write_text(json.dumps(report), encoding="utf-8")
    overflow = report["int8_corrupted_cooccurrence_cells"]
    assert council.pair_context_v2_evidence_current(root, out, csv, overflow, report["history_draws"])
    role = council.data_steward(root, out, NOW)
    old = next(x for x in role["findings"] if x["code"] == "PAIR_CONTEXT_INT8_OVERFLOW")
    assert role["status"] == "watch"  # v1 remains locked; not Production migrated
    assert "candidate_report=current_independently_verified" in old["evidence"]
    assert "pre-registered Future-OOS" in old["next_action"]

    report["implementation_sha256"] = "0" * 64
    (out / "pair_context_v2_validation.json").write_text(json.dumps(report), encoding="utf-8")
    assert not council.pair_context_v2_evidence_current(root, out, csv, overflow, report["history_draws"])
    role = council.data_steward(root, out, NOW)
    old = next(x for x in role["findings"] if x["code"] == "PAIR_CONTEXT_INT8_OVERFLOW")
    assert "candidate_report=missing_or_stale_do_not_claim_verified" in old["evidence"]
    assert role["status"] == "watch"


def test_pair_context_v2_report_must_not_claim_promotability(root):
    import pair_context_v2 as pc
    out = root / "loto7_agent_output"
    csv = root / "loto7.csv"
    report = pc.diagnostics(csv, last_n=3)
    report["promotion_authorized"] = True
    (out / "pair_context_v2_validation.json").write_text(json.dumps(report), encoding="utf-8")
    assert not council.pair_context_v2_evidence_current(root, out, csv, report["int8_corrupted_cooccurrence_cells"], report["history_draws"])
    assert council.data_steward(root, out, NOW)["status"] == "watch"


def test_current_release_deadline_and_canonical_evidence(tmp_path, monkeypatch):
    out = tmp_path / "loto7_agent_output"
    out.mkdir()
    (out / "source_validation.json").write_text(json.dumps({
        "sources": {"official_schedule": {"round": 708, "date": "2026-12-18"}}
    }))
    state = out / "weekly_production_prediction_state.json"
    state.write_text(json.dumps({"published": False}))
    early = datetime(2026, 12, 18, 16, 59, tzinfo=JST)
    cutoff = datetime(2026, 12, 18, 17, 0, tzinfo=JST)
    assert council.release_operations(out, 707, early)["status"] == "ok"
    result = council.release_operations(out, 707, cutoff)
    assert result["status"] == "block"
    assert result["findings"][0]["code"] == "PRODUCTION_DEADLINE_PASSED"
    state.write_text(json.dumps({"published": True, "target_round": "第708回"}))
    result = council.release_operations(out, 707, cutoff)
    assert result["status"] == "block"
    assert result["findings"][0]["code"] == "PRODUCTION_LEDGER_INCONSISTENT"
    seen = []
    def verified(repo, now):
        seen.append((repo, now))
        return {"status": "VERIFIED_PUBLISHED", "target_round": 708, "detail": "verified"}
    monkeypatch.setattr(council, "inspect_publication", verified)
    assert council.release_operations(out, 707, cutoff)["status"] == "ok"
    assert council.release_operations(out, 707, cutoff + timedelta(days=1))["status"] == "ok"
    assert seen[-1] == (tmp_path, cutoff + timedelta(minutes=1))


def test_council_writer_uses_shallow_checkout_without_removing_read_only_regressions():
    workflow = Path(".github/workflows/agent_role_council.yml").read_text()
    reader, writer = workflow.split("  publish-research-only:", 1)
    assert "fetch-depth: 0" in reader
    assert "ci_verify_frozen_regressions.sh tests/test_agent_role_council.py" in reader
    assert "tests/test_live_evidence_boundaries.py" in reader
    assert "fetch-depth: 1" in writer
    assert "persist-credentials: true" in writer
    assert "python -m pip install pytest" not in writer
    assert "git reset --hard origin/main" in writer
    assert "git push origin HEAD:main" in writer
