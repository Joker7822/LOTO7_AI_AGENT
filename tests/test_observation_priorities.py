from datetime import datetime, timezone
from pathlib import Path
import pytest

import observation_priorities as obs


def sample():
    proof = dict(status=obs.BLOCK, latest_resolved_round=707, research_mode="WAIT_FOR_NEW_DATA",
                 source_trusted=True, draw_csv_sha256="a"*64, guard_data_sha256="a"*64,
                 new_optimizer_trials_authorized=False)
    forward = dict(legacy_status=obs.BLOCK, latest=707, pending_target=708, status="WAITING_FOR_RESULT")
    pub = dict(automatic_adoption=False, production_changed=False, future_registry_changed=False)
    return proof, forward, pub, {}, datetime.now(timezone.utc)


@pytest.mark.parametrize("idx,key,value", [
    (0,"source_trusted",False), (0,"status","READY_FOR_BOUNDED_RESEARCH"),
    (0,"guard_data_sha256","b"*64), (0,"new_optimizer_trials_authorized",True),
    (1,"pending_target",709), (1,"legacy_status","unknown"), (1,"latest",706),
    (2,"production_changed",True), (2,"automatic_adoption",True), (2,"future_registry_changed",True)])
def test_reject(idx,key,value):
    args=sample()
    args[idx][key]=value
    with pytest.raises(ValueError):
        obs.build(*args)


def test_observe_wait_and_grade_without_authority():
    args=sample()
    for status, target in (("WAITING_FOR_RESULT",708),("READY_TO_GRADE",707)):
        args[1].update(status=status,pending_target=target)
        q=obs.build(*args)
        assert q["counts"]["block"] == 1 and q["observation_only"]
        assert all(q["authority"][k] is False for k in obs.DENIED)
        assert all(t["safe_autonomous_action"]=="report_only" and not t["new_optimizer_trials_authorized"]
                   and not t["forecast_or_production_change_authorized"] for t in q["tasks"])


def test_read_current_audits_without_mutation():
    import json
    root=Path(__file__).resolve().parents[1]
    proof=obs.check(root)
    if proof["status"] != obs.BLOCK:
        return
    forward,_=obs.audit(root)
    pub=json.loads((root/"loto7_agent_output/research_verified_publications.json").read_bytes())
    assert obs.build(proof,forward,pub,{},datetime.now(timezone.utc))["top_priority"]=="KEEP_701_BLOCK"
