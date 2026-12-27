import hashlib
import json
from pathlib import Path
import pytest
import research_generation_sync as sync

def fixture(root,monkeypatch):
    out=root/"loto7_agent_output"
    out.mkdir()
    csv=root/"loto7.csv"
    csv.write_bytes(b"new verified draw")
    sha=hashlib.sha256(csv.read_bytes()).hexdigest()
    old="a"*64
    def write(name,value):
        (out/name).write_text(json.dumps(value),encoding="utf-8")
    write("source_validation.json",{"latest":{"round":707,"date":"2026-12-11"},
          "verification_provenance":{"draw_csv_sha256":sha},
          "sources":{"official_schedule":{"round":708,"date":"2099-01-02"}}})
    write("research_cycle_guard.json",{"data_sha256":old,"mode":"WAIT_FOR_NEW_DATA","search_enabled":False,
          "signal_trials_this_data":602,"max_signal_trials_per_data":800})
    write("v4_research_state.json",{"current_data_sha":old})
    for name in ("shadow_registry.json","future_holdout_registry.json"):
        write(name,{"target_round":707,"base_data_sha":old,"frozen_at_jst":"2026-12-04T23:12:00+09:00"})
    write("future_holdout_state.json",{"graded_rounds":[706],"protocol_lock_status":"verified"})
    monkeypatch.setattr(sync,"validate_trusted_source",lambda *a: {"trusted":True,"secondary":["other"],"round":707})
    return out,sha,write

def test_verified_one_round_transition(tmp_path,monkeypatch):
    out,sha,write=fixture(tmp_path,monkeypatch)
    before={p.name:p.read_bytes() for p in out.iterdir()}
    assert sync.inspect(tmp_path)["status"]=="PENDING_GENERATION_SYNC"
    assert before=={p.name:p.read_bytes() for p in out.iterdir()}
    write("research_cycle_guard.json",{"data_sha256":sha,"mode":"SEARCH","search_enabled":True,
           "signal_trials_this_data":0,"max_signal_trials_per_data":800})
    write("v4_research_state.json",{"current_data_sha":sha})
    for name in ("shadow_registry.json","future_holdout_registry.json"):
        write(name,{"target_round":708})
    assert sync.inspect(tmp_path)["status"]=="CURRENT"

def test_no_retroactive_or_untrusted_sync(tmp_path,monkeypatch):
    out,sha,write=fixture(tmp_path,monkeypatch)
    monkeypatch.setattr(sync,"validate_trusted_source",lambda *a: {"trusted":False,"round":707})
    with pytest.raises(ValueError,match="independently verified"):
        sync.inspect(tmp_path)
    monkeypatch.setattr(sync,"validate_trusted_source",lambda *a: {"trusted":True,"secondary":["other"],"round":707})
    write("shadow_registry.json",{"target_round":707,"base_data_sha":"a"*64,"frozen_at_jst":"2026-12-11T20:00:00+09:00"})
    with pytest.raises(ValueError,match="pre-draw"):
        sync.inspect(tmp_path)

def test_owner_syncs_before_live_assertions():
    text=Path(".github/workflows/continuous_loto7_v4.yml").read_text()
    assert text.index("research_generation_sync.py --apply")<text.index("tests/test_live_evidence_boundaries.py")
    assert "Friday Result Check Watchdog" in text


def test_current_generation_event_skips_only_redundant_full_regression():
    w=Path(".github/workflows/continuous_loto7_v4.yml").read_text()
    sync_step=w.split("id: generation_sync",1)[1].split("      - name:",1)[0]
    assert "python -m pytest -q tests/test_live_evidence_boundaries.py" in sync_step
    full=w.split("      - name: Verify newest evidence and locked historical regressions",1)[1].split("      - name:",1)[0]
    assert "if: github.event_name != 'workflow_run' || steps.generation_sync.outputs.status == 'SYNCED'" in full
    assert "bash scripts/ci_verify_frozen_regressions.sh" in full
    assert "steps.generation_sync.outputs.status == 'CURRENT'" in w


def test_isolated_validation_syncs_before_live_assertions():
    for name in ("always_on_accuracy_research", "strict_oos_bootstrap"):
        text = Path(f".github/workflows/{name}.yml").read_text()
        assert text.index("python research_generation_sync.py --apply") < text.index("tests/test_live_evidence_boundaries.py", text.index("jobs:"))
