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
