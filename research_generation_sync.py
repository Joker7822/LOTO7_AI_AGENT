"""Recover the verified one-draw generation transition through the existing v4 owner.

No SHA relabeling, retrospective freeze, or Production publication. The CLI
checks the previous frozen registries before applying the normal grade/freeze
pipeline, and verifies the new generation before its caller can commit.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import subprocess
import sys
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from joint_set_v2_signal_oos_guard import validate_trusted_source

JST=timezone(timedelta(hours=9))

def load(out,name):
    value=json.loads((out/name).read_text(encoding="utf-8"))
    if not isinstance(value,dict):
        raise ValueError("expected object: "+name)
    return value

def inspect(root):
    out=root/"loto7_agent_output"
    csv=root/"loto7.csv"
    sha=hashlib.sha256(csv.read_bytes()).hexdigest()
    src=load(out,"source_validation.json")
    latest=src["latest"]["round"]
    if type(latest) is not int:
        raise ValueError("invalid source round")
    guard=load(out,"research_cycle_guard.json")
    state=load(out,"v4_research_state.json")
    shadow=load(out,"shadow_registry.json")
    holdout=load(out,"future_holdout_registry.json")
    score=load(out,"future_holdout_state.json")
    mode=guard.get("mode")
    used,cap=guard.get("signal_trials_this_data"),guard.get("max_signal_trials_per_data")
    if mode not in ("SEARCH","VALIDATION_ONLY","WAIT_FOR_NEW_DATA") or guard.get("search_enabled") is not (mode=="SEARCH") or type(used) is not int or type(cap) is not int or not 0<=used<=cap<=800 or cap==0:
        raise ValueError("invalid existing research budget")
    if (guard.get("data_sha256")==sha and state.get("current_data_sha")==sha
            and shadow.get("target_round")==holdout.get("target_round")==latest+1):
        return {"status":"CURRENT","round":latest,"data_sha256":sha}
    proof=validate_trusted_source(csv,out/"source_validation.json")
    if not proof.get("trusted") or not proof.get("secondary") or proof.get("round")!=latest:
        raise ValueError("generation transition requires independently verified result")
    if (src.get("verification_provenance") or {}).get("draw_csv_sha256")!=sha:
        raise ValueError("source fingerprint mismatch")
    old=state.get("current_data_sha")
    if (not isinstance(old,str) or len(old)!=64 or any(c not in "0123456789abcdef" for c in old)
            or old==sha or guard.get("data_sha256")!=old
            or shadow.get("target_round")!=latest or holdout.get("target_round")!=latest
            or shadow.get("base_data_sha")!=old or holdout.get("base_data_sha")!=old):
        raise ValueError("not an intact one-round generation transition")
    draw=date.fromisoformat(src["latest"]["date"])
    cutoff=datetime.combine(draw,time(18),JST)
    for registry in (shadow,holdout):
        frozen=datetime.fromisoformat(registry["frozen_at_jst"])
        if frozen.tzinfo is None or frozen>=cutoff:
            raise ValueError("missing original pre-draw freeze")
    graded=score.get("graded_rounds")
    if not isinstance(graded,list) or not graded or graded[-1]!=latest-1:
        raise ValueError("holdout predecessor is not contiguous")
    if score.get("protocol_lock_status")!="verified":
        raise ValueError("prospective protocol not verified")
    schedule=(src.get("sources") or {}).get("official_schedule") or {}
    if schedule.get("round")!=latest+1:
        raise ValueError("next draw schedule not verified")
    next_date=date.fromisoformat(schedule["date"])
    if next_date<=draw or datetime.now(JST)>=datetime.combine(next_date,time(18),JST):
        raise ValueError("next freeze would be retrospective")
    return {"status":"PENDING_GENERATION_SYNC","round":latest,"data_sha256":sha,"previous_data_sha256":old}

def apply(root):
    report=inspect(root)
    if report["status"]=="CURRENT":
        return report
    out=root/"loto7_agent_output"
    # Keep the exact input and the old append-only grade prefix.
    protected=[root/"loto7.csv",out/"source_validation.json",out/"predictions.csv",
               out/"prediction_corrections.csv",out/"weekly_production_prediction_state.json",
               out/"latest_prediction.txt",out/"candidate_tickets.csv",out/"agent_state.json"]
    before={p:p.read_bytes() if p.exists() else None for p in protected}
    results=out/"future_holdout_results.csv"
    prefix=results.read_bytes()
    def run(*args):
        subprocess.run([sys.executable,*args],cwd=root,check=True)
    run("research_v4_no_production.py","--csv","loto7.csv","--out-dir","loto7_agent_output",
        "--champion-file","loto7_agent_output/model_champion.json","--research-state","loto7_agent_output/v4_research_state.json",
        "--candidate-pool","loto7_agent_output/candidate_pool.json","--shadow-registry","loto7_agent_output/shadow_registry.json",
        "--oos-state","loto7_agent_output/oos_candidate_state.json","--oos-results","loto7_agent_output/shadow_oos_results.csv",
        "--source-report","loto7_agent_output/source_validation.json","--challengers","6")
    run("research_cycle_guard.py","--csv","loto7.csv","--out-dir","loto7_agent_output",
        "--research-state","loto7_agent_output/v4_research_state.json","--feedback-state","loto7_agent_output/research_feedback_state.json",
        "--max-trials","800","--max-stale-generations","300")
    after=inspect(root)
    score=load(out,"future_holdout_state.json")
    if after["status"]!="CURRENT" or score["graded_rounds"][-1]!=report["round"]:
        raise ValueError("generation transition did not grade the original holdout")
    if not results.read_bytes().startswith(prefix):
        raise ValueError("existing holdout result prefix changed")
    if any((p.read_bytes() if p.exists() else None)!=value for p,value in before.items()):
        raise ValueError("generation sync attempted to modify Production or source evidence")
    return {**after,"status":"SYNCED","previous_data_sha256":report["previous_data_sha256"]}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--repo-root",type=Path,default=Path("."))
    parser.add_argument("--apply",action="store_true")
    parser.add_argument("--github-output",action="store_true")
    args=parser.parse_args()
    root=args.repo_root.resolve()
    report=apply(root) if args.apply else inspect(root)
    print(json.dumps(report,sort_keys=True))
    if args.github_output:
        with open(os.environ["GITHUB_OUTPUT"],"a",encoding="utf-8") as f:
            f.write("status="+report["status"]+"\n")
            f.write("ready="+("true" if report["status"] in ("CURRENT","SYNCED") else "false")+"\n")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as f:
            f.write("Research generation: **"+report["status"]+"**, round "+str(report["round"])+"\n")
    return 0

if __name__=="__main__":
    raise SystemExit(main())
