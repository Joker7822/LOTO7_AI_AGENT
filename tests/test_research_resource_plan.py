import hashlib
import json
from datetime import datetime
from pathlib import Path

from research_resource_plan import plan, JST


def fixture(root):
    out=root/"loto7_agent_output"
    out.mkdir()
    (root/"loto7.csv").write_bytes(b"verified history")
    sha=hashlib.sha256(b"verified history").hexdigest()
    def put(name, obj):
        (out/name).write_text(json.dumps(obj))
    put("source_validation.json",{"status":"ok","verification":"verified_two_result_sources",
        "latest":{"round":707},"verification_provenance":{"draw_csv_sha256":sha}})
    put("research_cycle_guard.json",{"data_sha256":sha,"mode":"WAIT_FOR_NEW_DATA",
        "search_enabled":False,"validation_complete":True,"signal_trials_this_data":600,"max_signal_trials_per_data":800})
    put("recursive_self_evolution_state.json",{"evaluation_data_sha256":sha,"recorded_rounds":707,
        "independent_source_verified":True,"generations_total":529487})
    put("matched_budget_null_calibration_summary.json",{"data_sha256":sha,"matched_signal_trial_budget":600,
        "calibration_complete":True,"completed_worlds":64,"target_worlds":64})
    put("future_holdout_state.json",{"trusted_draws":14,"horizon_trusted_draws":26})
    put("joint_set_v2_signal_oos_state.json",{"trusted_draws":7,"horizon_trusted_draws":26})
    return out


def at(hour):
    return datetime(2026,12,14,hour,11,tzinfo=JST)


def test_waiting_history_runs_four_scheduled_hours_and_never_duplicate_events(tmp_path):
    out=fixture(tmp_path)
    before={p:p.read_bytes() for p in out.iterdir()}
    assert [h for h in range(24) if plan(tmp_path,"schedule",at(h))["run_recursive"]]==[0,6,12,18]
    assert not plan(tmp_path,"workflow_run",at(6))["run_recursive"]
    for event in ("workflow_dispatch","push","pull_request"):
        assert plan(tmp_path,event,at(7))["run_recursive"]
    assert before=={p:p.read_bytes() for p in out.iterdir()}


def test_new_history_or_incomplete_validation_never_throttles(tmp_path):
    out=fixture(tmp_path)
    p=out/"matched_budget_null_calibration_summary.json"
    j=json.loads(p.read_text())
    j["completed_worlds"]=63
    p.write_text(json.dumps(j))
    assert plan(tmp_path,"workflow_run",at(7))["run_recursive"]
    j["completed_worlds"]=64
    p.write_text(json.dumps(j))
    (tmp_path/"loto7.csv").write_bytes(b"new draw")
    assert plan(tmp_path,"schedule",at(7))["run_recursive"]
    p.unlink()
    assert plan(tmp_path,"workflow_run",at(7))["run_recursive"]


def test_oos_results_do_not_control_resource_gate(tmp_path):
    out=fixture(tmp_path)
    p=out/"future_holdout_state.json"
    p.write_text(json.dumps({"trusted_draws":14,"horizon_trusted_draws":26,"random_e_value":100}))
    assert not plan(tmp_path,"workflow_run",at(7))["run_recursive"]
    p.write_text(json.dumps({"trusted_draws":14,"horizon_trusted_draws":26,"random_e_value":0.001}))
    assert not plan(tmp_path,"workflow_run",at(7))["run_recursive"]


def test_workflow_rechecks_latest_main_before_isolated_scientific_writer():
    w=Path(".github/workflows/recursive_self_evolution.yml").read_text()
    assert 'cron: "11 * * * *"' in w
    assert "needs.validate-recursive-agent.outputs.run_research == 'true'" in w
    assert w.index("id: resource_plan")<w.index("python -m pip install")
    pub=w.split("  publish-research-only:",1)[1]
    assert pub.index("git reset --hard origin/main")<pub.index('PLAN=$(python research_resource_plan.py')
    assert pub.index('PLAN=$(python research_resource_plan.py')<pub.index("python recursive_self_evolution_runtime.py --repo-root . --seconds 25")
    assert "python recursive_self_evolution_agent.py --repo-root" not in pub
    assert pub.index("python recursive_self_evolution_runtime.py --repo-root . --seconds 25")<pub.index("git add --")


def plateau(root, best=98):
    from research_resource_plan import fingerprint
    out = fixture(root)
    def update(name, **kwargs):
        path = out / name
        obj = json.loads(path.read_text())
        obj.update(kwargs)
        path.write_text(json.dumps(obj))
        return obj
    sha = hashlib.sha256(b"verified history").hexdigest()
    update("source_validation.json", verification_provenance=dict(
        draw_csv_sha256=sha, independent_domains=True))
    update("research_cycle_guard.json", mode="VALIDATION_ONLY", validation_complete=False,
           max_stale_generations=300, generations_since_plateau_anchor=300,
           reasons=["signal_parent_plateau"])
    summary = update("matched_budget_null_calibration_summary.json", completed_worlds=1,
                     matched_max_stale_generations=300, calibration_complete=False)
    state = dict(summary=summary, data_sha256=sha, trial_budget=600, target_worlds=64,
                 max_stale_generations=300, worlds=[dict(world_index=0, trial_budget=600,
                                                         candidate_trials=600)])
    (out/"matched_budget_null_calibration_state.json").write_text(json.dumps(state))
    winner = dict(research_data_sha256=sha, generation=best, assessment=dict(
        historical_selection_only=True, prospective_improvement_proven=False, fitness=0.01))
    snapshot = update("recursive_self_evolution_state.json", generations_total=100,
                      last_run_search=dict(attempts=10, duplicate_skips=2),
                      research_champion=winner, hall_of_fame=[winner])
    entry = dict(snapshot_sha256=fingerprint(snapshot), evaluation_data_sha256=sha,
                 last_generation=100, candidate_attempts=10, duplicate_skips=2, candidates_evaluated=8)
    entry["record_sha256"] = fingerprint(entry)
    entry["snapshot"] = update("recursive_self_evolution_state.json",
                               last_record_sha256=entry["record_sha256"])
    (out/"recursive_self_evolution_journal.jsonl").write_text(json.dumps(entry))
    return out


def test_confirmed_plateau_defers_only_optional_search(tmp_path):
    out = plateau(tmp_path)
    before = {p:p.read_bytes() for p in out.iterdir()}
    assert [h for h in range(24) if plan(tmp_path,"schedule",at(h))["run_recursive"]] == list(range(0,24,3))
    decision = plan(tmp_path,"workflow_run",at(6))
    assert not decision["run_recursive"]
    assert decision["calibration_priority"]["remaining_worlds"] == 63
    assert not decision["calibration_priority"]["promotion_authorized"]
    for event in ("push","pull_request","workflow_dispatch"):
        assert plan(tmp_path,event,at(7))["run_recursive"]
    assert before == {p:p.read_bytes() for p in out.iterdir()}


def test_no_improvement_entire_slice_halves_frequency(tmp_path):
    out = plateau(tmp_path, best=90)
    for score in (0.001, 1000):
        (out/"future_holdout_state.json").write_text(json.dumps({"random_e_value":score}))
        assert [h for h in range(24) if plan(tmp_path,"schedule",at(h))["run_recursive"]] == [0,6,12,18]


def test_partial_validation_requires_matching_evidence(tmp_path):
    out = plateau(tmp_path)
    for path in [out/"recursive_self_evolution_journal.jsonl",
                 out/"matched_budget_null_calibration_state.json",
                 out/"recursive_self_evolution_state.json", out/"research_cycle_guard.json",
                 out/"source_validation.json", tmp_path/"loto7.csv"]:
        saved = path.read_bytes()
        path.write_bytes(b"{}")
        assert plan(tmp_path,"workflow_run",at(7))["run_recursive"]
        path.write_bytes(saved)
    state = out/"matched_budget_null_calibration_state.json"
    obj = json.loads(state.read_text())
    obj["worlds"][0]["candidate_trials"] = 601
    state.write_text(json.dumps(obj))
    assert plan(tmp_path,"schedule",at(7))["run_recursive"]
