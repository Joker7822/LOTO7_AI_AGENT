"""Replay only historical input blobs. Run current verifier and current tests."""
import subprocess
import json

import pytest

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

spec = spec_from_file_location("literature_suite", Path(__file__).with_name("test_online_literature_auto_verify.py"))
suite = module_from_spec(spec)
spec.loader.exec_module(suite)


# Run ID, original checkout, expected discovery mode from the incident.
CASES = [
    (47548062781, "9f3d26533ea1930a76595cec5db178c9ed9f3b1a", "VALIDATION_ONLY"),
    (47498720886, "ed8d7fb52d9a1e9bce0874cbc8a6b29b71a9ab78", "VALIDATION_ONLY"),
    (47447136510, "50215eece12466c2fddeb799f946d824dce0db2c", "VALIDATION_ONLY"),
    (46211872900, "d5659bbbf3c357d363c803034830a214e070760c", "VALIDATION_ONLY"),
    (46168980855, "79f1e92142bf31ff72891d55e064a4570052ec3e", "VALIDATION_ONLY"),
    (46125558663, "727b0e9ffe7c868acf6b8f70bdcdc9cb64ef722c", "SEARCH"),
    (45259982905, "b0b59772197dcf098cc6c96be3a47b25ef8c62fb", "WAIT_FOR_NEW_DATA"),
    (45136162073, "ff26ce93ea890be0047a16fbca784a1fe7b3f32c", "WAIT_FOR_NEW_DATA"),
    (45075082823, "56a82e44e29be7645c828fa15634ebcdede18103", "WAIT_FOR_NEW_DATA"),
    (45044815630, "1f91ee6e23181566385904e55f7c0022255801f8", "WAIT_FOR_NEW_DATA"),
    (44998036015, "9228eda0e5818d9282a9a6c5aca0aae7f0612269", "WAIT_FOR_NEW_DATA"),
    (44953640721, "9af276dd4c81fd19128cbe764f8b413e12d5b3f0", "WAIT_FOR_NEW_DATA"),
    (44906455789, "96b6f84ef8854f376305dd471b9c620654cbeefe", "VALIDATION_ONLY"),
    (44851783724, "43baef0766b209684f2d8ac0b62beb8556d95d31", "SEARCH"),
]


@pytest.mark.parametrize("run,commit,mode", CASES, ids=[str(c[0]) for c in CASES])
def test_incident(tmp_path, run, commit, mode):
    out = tmp_path / "loto7_agent_output"
    out.mkdir()
    files = (suite.discovery.STATE, suite.discovery.LEDGER, suite.paper_guard.EVIDENCE)
    for name in files:
        (out / name).write_bytes(subprocess.check_output(
            ["git", "show", f"{commit}:loto7_agent_output/{name}"], cwd=suite.ROOT))
    state = suite.discovery.read_json(out / suite.discovery.STATE)
    assert state["research_mode"] == mode
    evidence = out / suite.paper_guard.EVIDENCE
    original = evidence.read_bytes()
    previous = json.loads(original)
    assert previous["discovery_tip_sha256"] != state["last_record_sha256"]
    assert previous["priority_rotation_cursor"] == 1
    fresh = suite.agent.build(tmp_path, fetch=suite.provider_fetch(tmp_path), now=suite.NOW)
    assert fresh["priority_rotation_cursor"] == 0
    assert fresh["rotation_start_index"] == 0
    assert fresh["research_mode"] == mode
    assert fresh["automatic_adoption"] is False
    assert evidence.read_bytes() == original
    for check in (
        suite.test_only_verified_discovery_state_matters_not_old_lottery_snapshot,
        suite.test_unreviewed_paper_claim_approval_refused,
        suite.test_bad_previous_verified_status_does_not_bypass_two_source,
        suite.test_rotation_cursor_bad_input_rejected,
        suite.test_priority_queue_checks_conflict_before_rotation_without_starving_others,
    ):
        evidence.write_bytes(original)
        check(tmp_path)
