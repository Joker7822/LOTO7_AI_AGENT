"""Read-only workload coordination, not scientific model selection.

The only controlled workload is optional recursive historical optimization.
No prospective grades, official forecasts, research caps or registered models
are changed. Missing/inconsistent metadata delegates to the existing full
validation path rather than hiding a possible new draw or error.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

JST=timezone(timedelta(hours=9))
WAIT_HOURS=(0,6,12,18)
TRUST="verified_two_result_sources"


def read(out,name):
    obj=json.loads((out/name).read_text(encoding="utf-8"))
    if not isinstance(obj,dict):
        raise ValueError("expected object: "+name)
    return obj


def plan(root, event, now):
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("timezone-aware clock required")
    out=root/"loto7_agent_output"
    result={"version":"research-resource-priority-v1","event":event,
            "checked_at_jst":now.astimezone(JST).isoformat(),
            "run_recursive":True,"reason":"full_validation_required",
            "production_changed":False,"prospective_protocol_changed":False,
            "priority_order":["verified_draw_and_publication","prospective_grade_and_freeze",
                              "registered_independent_validation","historical_diagnostics"]}
    try:
        digest=hashlib.sha256((root/"loto7.csv").read_bytes()).hexdigest()
        source=read(out,"source_validation.json")
        guard=read(out,"research_cycle_guard.json")
        recursive=read(out,"recursive_self_evolution_state.json")
        calibration=read(out,"matched_budget_null_calibration_summary.json")
        holdout=read(out,"future_holdout_state.json")
        signal=read(out,"joint_set_v2_signal_oos_state.json")
        latest=source["latest"]["round"]
        used,cap=guard["signal_trials_this_data"],guard["max_signal_trials_per_data"]
        mode=guard["mode"]
        if (type(latest) is not int or type(used) is not int or type(cap) is not int
            or not 0<=used<=cap<=800 or cap==0
            or mode not in ("SEARCH","VALIDATION_ONLY","WAIT_FOR_NEW_DATA")
            or guard.get("search_enabled") is not (mode=="SEARCH")):
            raise ValueError("invalid guard")
        result.update(latest_round=latest, research_mode=mode,
            v4_generation=guard.get("generation"),v4_trials=used,v4_limit=cap,
            recursive_generations=recursive.get("generations_total"),
            future_oos={"trusted":holdout.get("trusted_draws"),"required":holdout.get("horizon_trusted_draws")},
            joint_signal_oos={"trusted":signal.get("trusted_draws"),"required":signal.get("horizon_trusted_draws")},
            matched_null={"completed":calibration.get("completed_worlds"),"required":calibration.get("target_worlds"),
                          "p_value":calibration.get("empirical_tail_p_vs_matched_null_search")})
        current=(source.get("status")=="ok" and source.get("verification")==TRUST
                 and source.get("verification_provenance",{}).get("draw_csv_sha256")==digest
                 and guard.get("data_sha256")==digest
                 and recursive.get("evaluation_data_sha256")==digest
                 and recursive.get("recorded_rounds")==latest
                 and recursive.get("independent_source_verified") is True
                 and calibration.get("data_sha256")==digest
                 and calibration.get("matched_signal_trial_budget")==used
                 and calibration.get("calibration_complete") is True
                 and type(calibration.get("completed_worlds")) is int
                 and calibration.get("completed_worlds")==calibration.get("target_worlds")
                 and calibration["completed_worlds"]>0
                 and guard.get("validation_complete") is True)
        # This only reduces compute for the already-settled, identical history.
        # Never throttle a new draw, a missing/incomplete validation, manual
        # dispatch, push or PR. No interim OOS score determines allocation.
        if current and mode=="WAIT_FOR_NEW_DATA":
            if event=="workflow_run":
                result.update(run_recursive=False,reason="same_history_event_already_validated")
            elif event=="schedule" and now.astimezone(JST).hour not in WAIT_HOURS:
                result.update(run_recursive=False,reason="waiting_history_reduced_cadence")
            elif event=="schedule":
                result["reason"]="waiting_history_periodic_research"
            else:
                result["reason"]="explicit_validation_or_research"
        else:
            result["reason"]="new_or_unsettled_history_full_validation"
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        result["reason"]="missing_or_inconsistent_metadata_full_validation"
    return result


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--repo-root",type=Path,default=Path("."))
    parser.add_argument("--event",default="workflow_dispatch")
    parser.add_argument("--github-output",action="store_true")
    args=parser.parse_args()
    result=plan(args.repo_root,args.event,datetime.now(JST))
    print(json.dumps(result,sort_keys=True,allow_nan=False))
    if args.github_output:
        with open(os.environ["GITHUB_OUTPUT"],"a",encoding="utf-8") as f:
            f.write("run_research="+str(result["run_recursive"]).lower()+"\n")
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as f:
            f.write("## Research resource priority\n\n")
            f.write("Decision: **"+result["reason"]+"**\n\n")
            f.write("```json\n"+json.dumps(result,indent=2,allow_nan=False)+"\n```\n")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
