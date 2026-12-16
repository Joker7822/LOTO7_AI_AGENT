import json
from datetime import datetime
from pathlib import Path
import pytest
from research import accuracy_extension_recovery as recovery

def test_missed_legacy_registration_is_not_restarted():
    root=Path(".")
    out=root/"loto7_agent_output"
    if not (out/"science_recovery_v2_initial.json").exists():
        pytest.skip("historical fixture predates independent recovery")
    assert recovery.legacy_status(root)=="BLOCKED_MISSING_PREFROZEN_701"

def test_actual_initial_and_successors_are_read_only():
    root=Path(".")
    out=root/"loto7_agent_output"
    if not (out/"science_recovery_v2_initial.json").exists():
        pytest.skip("historical fixture predates independent recovery")
    paths=list(out.glob("science_recovery_v2_*.json"))
    before={p:p.read_bytes() for p in paths}
    result,frozen=recovery.audit(root)
    assert result["pending_target"]==707+result["verified_draws"]
    assert frozen["target"]==result["pending_target"]
    assert not result["production_promotion"]
    assert before=={p:p.read_bytes() for p in paths}

def test_tampered_source_record_is_rejected():
    root=Path(".")
    x,clean,latest=recovery.ledger.validated_draws(root/"loto7.csv")
    report=json.loads((root/"loto7_agent_output/source_validation.json").read_text())
    report["verification"]="forged"
    with pytest.raises(ValueError,match="archived result mismatch"):
        recovery.check_source_record(report,x,clean,latest)

def test_waiting_does_not_generate_or_write(monkeypatch,tmp_path):
    monkeypatch.setattr(recovery,"audit",lambda root: ({"status":"WAITING_FOR_RESULT"},{}))
    assert recovery.advance(tmp_path)=={"status":"WAITING_FOR_RESULT"}
    assert not list(tmp_path.iterdir())


def test_audited_readiness_is_fail_closed():
    assert recovery.write_required({"status":"READY_TO_GRADE","latest":708,"pending_target":708})
    assert not recovery.write_required({"status":"WAITING_FOR_RESULT","latest":707,"pending_target":708})
    for status, latest, target in (
        ("READY_TO_GRADE",707,708), ("WAITING_FOR_RESULT",708,708),
        ("WAITING_FOR_RESULT",706,708), ("unknown",707,708),
        ("READY_TO_GRADE",True,708), ("READY_TO_GRADE",706,706),
    ):
        with pytest.raises(ValueError):
            recovery.write_required({"status":status,"latest":latest,"pending_target":target})


def test_github_output_uses_audited_status(monkeypatch,tmp_path):
    import sys
    output = tmp_path / "github-output"
    monkeypatch.setenv("GITHUB_OUTPUT",str(output))
    monkeypatch.setattr(sys,"argv",["recovery","--github-output"])
    monkeypatch.setattr(recovery,"audit",lambda root: (
        {"status":"WAITING_FOR_RESULT","latest":707,"pending_target":708},{}))
    recovery.main()
    assert output.read_text() == "write_required=false\n"


def test_writer_requires_successful_audit_and_rechecks_latest_main():
    workflow = Path(".github/workflows/accuracy_extension_agent.yml").read_text()
    reader, writer = workflow.split("  publish-recovery-only:",1)
    assert "steps.audit.outputs.write_required" in reader
    assert "--github-output" in reader
    assert "ci_verify_frozen_regressions.sh tests/test_accuracy_extension_agent.py" in reader
    assert "tests/test_prospective_recovery_v2.py" in reader
    assert "needs.prospective-extension.outputs.write_required == 'true'" in writer
    assert "needs.prospective-extension.result == 'success'" in writer
    assert "github.event_name != 'pull_request'" in writer
    assert "fetch-depth: 1" in writer
    assert writer.index("git reset --hard origin/main") < writer.index("--apply")
    assert "git merge-base --is-ancestor HEAD origin/main" in writer
