"""Historical research feedback -> bounded hypothesis-design review.

Deterministic rule-based adaptation of design checklists, not statistical
meta-model training. No interim prospective outcomes enter any rule.
No model, original draft, registration, trial budget or forecast is written.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

import research_feedback
from research_evidence_index import digest

VERSION = "research-meta-feedback-v1"
FILES = (
    "research_feedback_summary.json", "research_cycle_guard.json",
    "matched_budget_null_calibration_summary.json", "pair_context_v2_validation.json",
    "autonomous_evolution_state.json", "research_experiment_proposals.json",
)

# Locally authored controls; no external text is interpreted as an instruction.
RULES = {
    "OBJECTIVE_REGRESSION": ("all", "Compare the candidate and incumbent on identical prior-only targets and the predeclared objective."),
    "FULL_HISTORY_REGRESSION": ("all", "Require the existing full-history max-hit non-regression check."),
    "RECENT_WINDOW_REGRESSION": ("all", "Require the existing recent-120 score non-regression check; retain the full-history check."),
    "MATCHED_NULL_NOT_DISTINGUISHED": ("all", "Include the complete matched-budget search on fair synthetic draws and account for all candidate selection."),
    "SEARCH_PLATEAU": ("all", "Respect the existing data-scoped stop condition; do not restart or expand the optimizer on the same history."),
    "NUMERICAL_FIX_NOT_SKILL": ("all", "Verify numerical correctness with an independent wide-integer oracle; test predictive performance separately."),
    "BLOCK_INSTABILITY": ("distribution_shift", "Report predeclared chronological block scores separately; do not tune on an interim prospective outcome."),
    "PREFREEZE_MISSING": ("all", "Require immutable model, history and timestamp evidence before the outcome; do not backfill missing forecasts."),
    "LATE_CONFIRMATION_POLICY": ("all", "Freeze the endpoint, comparator, sample horizon and decision criterion before the first eligible outcome."),
}


def read(path):
    obj=json.loads(path.read_bytes())
    if not isinstance(obj,dict):
        raise ValueError("expected JSON object")
    return obj


def finite(*values):
    return all(type(x) in (int,float) and math.isfinite(x) for x in values)


def derive(data, sha, lifecycle):
    lessons={}
    def add(code, source, observation):
        scope,control=RULES[code]
        lessons[code]={"id":code,"scope":scope,"source":source,"observation":observation,
                       "design_check":control,"new_trial_authorized":False}

    # Never silently turn an older snapshot into a current lesson.
    feedback,guard,null,pair,auto,plans=(data[n] for n in FILES)
    stale=[]
    for name,doc in zip(FILES[:5],(feedback,guard,null,pair,auto)):
        if doc.get("data_sha256")!=sha:
            stale.append(name)

    if FILES[0] not in stale:
        if feedback.get("independent_evidence") is not False or feedback.get("production_promotion_eligible") is not False:
            raise ValueError("invalid historical feedback authority")
        if feedback.get("replayed") is True:
            c,i=feedback["candidate_summary"],feedback["incumbent_summary"]
            for obj in (c,i):
                if (obj["data_sha256"]!=sha or obj["independent_evidence"] is not False
                    or obj["promotion_eligible"] is not False or
                    not finite(obj["feedback_objective"],obj["windows"]["full"]["max_hits"],
                               obj["windows"]["120"]["score"])):
                    raise ValueError("invalid historical comparator")
            if any(c[k]!=i[k] for k in ("evaluated_rounds","min_train","pool_size","random_reps")):
                raise ValueError("unmatched historical comparator")
            if c["model_version"]!=feedback["candidate_version"] or i["model_version"]!=feedback["incumbent_version"]:
                raise ValueError("historical comparator identity mismatch")
            accepted,decision=research_feedback.decide_accept(c,i)
            if feedback["candidate_accepted"] is not accepted or decision!=feedback["decision"]:
                raise ValueError("historical feedback decision mismatch")
            for key,code in (("objective_improves","OBJECTIVE_REGRESSION"),
                             ("full_max_hits_not_regressed","FULL_HISTORY_REGRESSION"),
                             ("recent120_score_not_regressed","RECENT_WINDOW_REGRESSION")):
                if not decision["checks"][key]:
                    add(code,FILES[0],{"failed_check":key,"candidate":c["model_version"],
                        "incumbent":i["model_version"],"objective_gain":decision["objective_gain"]})

    if FILES[1] not in stale:
        if guard.get("mode")=="WAIT_FOR_NEW_DATA" and guard.get("search_enabled") is False:
            add("SEARCH_PLATEAU",FILES[1],{"mode":guard["mode"],
                "reasons":guard["reasons"],"same_data_trials":guard["signal_trials_this_data"],
                "generations_since_parent_change":guard["generations_since_parent_change"]})
    if FILES[2] not in stale and FILES[1] not in stale:
        p=null["empirical_tail_p_vs_matched_null_search"]
        if (null.get("calibration_complete") is True and
            null.get("completed_worlds")==null.get("target_worlds") and
            null.get("matched_signal_trial_budget")==guard["signal_trials_this_data"] and
            null.get("independent_evidence") is False and null.get("production_promotion_eligible") is False):
            if not finite(p) or not 0<=p<=1:
                raise ValueError("invalid matched null probability")
            # A descriptive review trigger, not a new confirmatory test.
            if p>=0.05:
                add("MATCHED_NULL_NOT_DISTINGUISHED",FILES[2],{"descriptive_p":p,
                    "worlds":null["completed_worlds"],"review_threshold":0.05})
    if FILES[3] not in stale:
        old,new=pair["int8_corrupted_cooccurrence_cells"],pair["int64_corrupted_cooccurrence_cells"]
        delta=pair["historical_mean_log_delta_v2_minus_v1"]
        if not finite(delta) or type(old) is not int or type(new) is not int or min(old,new)<0:
            raise ValueError("invalid numerical diagnostics")
        if (old>0 and new==0 and delta<=0 and pair.get("independent_evidence") is False
            and pair.get("prospective_edge_confirmed") is False):
            add("NUMERICAL_FIX_NOT_SKILL",FILES[3],{"legacy_cells":old,"corrected_cells":new,
                "historical_log_delta":delta})
    if FILES[4] not in stale:
        for trial in auto["trials"]:
            d=trial["diagnostic"]
            blocks=d["chronological_block_log_edges"]
            if not blocks or not finite(*blocks):
                raise ValueError("invalid block diagnostics")
            if (d.get("historical_only") is True and d.get("independent_future_evidence") is False
                and min(blocks)<0<max(blocks)):
                # Keep one lesson with every triggering trial, not a pooled score.
                previous=lessons.get("BLOCK_INSTABILITY",{}).get("observation",{}).get("trials",[])
                add("BLOCK_INSTABILITY",FILES[4],{"trials":previous+[{"id":trial["candidate_id"],
                    "block_log_edges":blocks}]})

    # Only registration integrity flags, never interim performance values.
    streams={r["id"]:r for r in lifecycle["registered_streams"]}
    if len(streams)!=len(lifecycle["registered_streams"]):
        raise ValueError("duplicate lifecycle stream")
    legacy=streams["legacy_accuracy_extension_701"]
    if legacy.get("original_freeze_missing") is True:
        add("PREFREEZE_MISSING","hypothesis_lifecycle.json",{"stream":legacy["id"],"phase":legacy["phase"]})
    h=streams["existing_holdout"]
    if h.get("strict_confirmation_policy_pre_outcome") is False:
        add("LATE_CONFIRMATION_POLICY","hypothesis_lifecycle.json",{"stream":h["id"],
            "registered_at_trusted_draws":h["confirmation_policy_registered_at_trusted_draws"]})

    drafts={r["id"]:r for r in lifecycle["drafts"]}
    if len(drafts)!=len(lifecycle["drafts"]) or set(drafts)!={p["proposal_id"] for p in plans["proposals"]}:
        raise ValueError("draft identity mismatch")
    cards=[]
    for p in sorted(plans["proposals"],key=lambda p:p["proposal_id"]):
        draft=drafts[p["proposal_id"]]
        if draft["draft_sha256"]!=digest(p) or draft["preregistered"] is not False or draft["experiment_authorized"] is not False:
            raise ValueError("draft fingerprint or authority mismatch")
        ids=sorted(k for k,v in lessons.items() if v["scope"] in ("all",p["topic"]))
        cards.append({"proposal_id":p["proposal_id"],"original_draft_sha256":draft["draft_sha256"],
            "topic":p["topic"],"review_check_ids":ids,
            "additional_review_checks":[lessons[k]["design_check"] for k in ids],
            "original_draft_changed":False,"experiment_authorized":False})
    return {"version":VERSION,"history_sha256":sha,"stale_historical_inputs":stale,
        "lessons":[lessons[k] for k in sorted(lessons)],"next_hypothesis_design_reviews":cards,
        "new_trials_started":0,"model_training_started":False,"production_changed":False,
        "interim_prospective_performance_used":False,"existing_registration_changed":False,
        "scope":"rule_based_historical_feedback_to_review_checklists_only"}


def build(root, lifecycle):
    out=root/"loto7_agent_output"
    raw=(root/"loto7.csv").read_bytes()
    sha=hashlib.sha256(raw).hexdigest()
    if lifecycle.get("version")!="research-hypothesis-lifecycle-v1" or any(lifecycle.get(k) is not False for k in
        ("production_changed","prior_registrations_changed","scores_pooled","automatic_promotion_authorized")):
        raise ValueError("invalid lifecycle authority")
    tracked=lifecycle["input_file_sha256"]
    if tracked.get("loto7.csv")!=sha or digest(tracked)!=lifecycle["input_snapshot_sha256"]:
        raise ValueError("lifecycle history mismatch")
    def current():
        return {name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in tracked}
    if current()!=tracked:
        raise ValueError("stale lifecycle evidence")
    buffers={name:(out/name).read_bytes() for name in FILES}
    data={name:json.loads(raw) for name,raw in buffers.items()}
    report=derive(data,sha,lifecycle)
    if any((out/name).read_bytes()!=raw for name,raw in buffers.items()) or current()!=tracked:
        raise RuntimeError("concurrent research input change")
    report["source_file_sha256"]={name:hashlib.sha256(raw).hexdigest() for name,raw in buffers.items()}
    report["lifecycle_sha256"]=digest(lifecycle)
    return report


def markdown(report):
    lines=["# Historical feedback to hypothesis design","",
           "Rule-based design reviews only; no new experiment or model update.","",
           f"- Lessons: {len(report['lessons'])}",
           f"- Draft review cards: {len(report['next_hypothesis_design_reviews'])}",""]
    lines.extend(f"- {r['id']}: {r['design_check']}" for r in report["lessons"])
    lines.extend(["","## Draft review assignments"])
    lines.extend(f"- {r['topic']}: {', '.join(r['review_check_ids'])}" for r in report["next_hypothesis_design_reviews"])
    lines.extend(["","Interim prospective performance was not used.",""])
    return "\n".join(lines)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--repo-root",type=Path,default=Path("."))
    p.add_argument("--out-dir",type=Path,required=True)
    a=p.parse_args()
    root=a.repo_root.resolve()
    dest=a.out_dir.resolve()
    if dest==root or dest.is_relative_to(root/"loto7_agent_output") or dest.is_relative_to(root/"research"):
        raise ValueError("separate report directory required")
    result=build(root,read(dest/"hypothesis_lifecycle.json"))
    (dest/"meta_feedback.json").write_text(json.dumps(result,indent=2,ensure_ascii=False,allow_nan=False)+"\n",encoding="utf-8")
    (dest/"meta_feedback.md").write_text(markdown(result),encoding="utf-8")
    print(json.dumps({"lessons":len(result["lessons"]),"draft_review_cards":len(result["next_hypothesis_design_reviews"]),
        "lesson_ids":[r["id"] for r in result["lessons"]]}))


if __name__=="__main__":
    main()
