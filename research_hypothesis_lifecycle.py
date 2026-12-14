"""Read-only lifecycle projection of drafts and existing registered research.

A hashed draft is not a preregistration. No approval, new freeze, training,
score pooling or retrospective registration is performed by this module.
At the fixed horizon, use the original protocol's decision semantics; failure
to meet a confirmation criterion is not proof that a null hypothesis is true.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

import research_evidence_index as evidence
import future_holdout_evidence as holdout_evidence
import research_specialist_agents as specialists
from research.accuracy_extension_recovery import audit as audit_recovery

VERSION = "research-hypothesis-lifecycle-v1"


def read(path):
    value = json.loads(path.read_bytes())
    if not isinstance(value, dict):
        raise ValueError("expected JSON object")
    return value


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def draft_records(plans, index, review):
    themes = {t["proposal_id"]: t for t in index["themes"]}
    stages = {}
    for task in review["theme_queue"]:
        for pid in task["proposal_ids"]:
            if pid in stages or task["experiment_authorized"] is not False:
                raise ValueError("invalid shared review authorization")
            stages[pid] = task["stage"]
    ids = [p["proposal_id"] for p in plans["proposals"]]
    if len(ids) != len(set(ids)) or set(ids) != set(themes) or set(ids) != set(stages):
        raise ValueError("draft identities disagree")
    result = []
    for p in plans["proposals"]:
        pid = p["proposal_id"]
        if any(p.get(k) is not False for k in (
            "experiment_approved", "code_execution_authorized",
            "new_trial_budget_granted", "future_oos_registration_created",
            "production_promotion_authorized",
        )):
            raise ValueError("draft carries unexpected experiment authority")
        t = themes[pid]
        if p["topic"] != t["topic"] or t["experiment_authorized"] is not False:
            raise ValueError("draft topic mismatch")
        # Keep the exact proposal as a fingerprint, not as instructions.
        draft = {k:p[k] for k in (
            "hypothesis","design","primary_metric","baseline",
            "required_controls","stop_conditions","critical_risk")}
        result.append({"id":pid,"topic":p["topic"],
            "phase":"DRAFT_BIBLIOGRAPHY_REVIEW" if stages[pid]=="verify_bibliographic_identity"
                    else "DRAFT_METHOD_REVIEW",
            "draft_sha256":evidence.digest(p),
            "review_identity_sha256":t["review_identity_sha256"],
            "origin_draw_sha256":t["origin_draw_sha256"],
            "origin_round":t["origin_round"],
            "draft_design":draft,
            "preregistered":False,"outcomes_consumed":0,
            "next_required_steps":["complete methodology review",
                "specify fixed endpoint, horizon, comparator and rejection criterion",
                "obtain separate authorization and pre-outcome registration"],
            "experiment_authorized":False})
    return sorted(result,key=lambda r:r["id"])


def fixed_phase(count, horizon):
    if type(count) is not int or type(horizon) is not int or horizon<=0 or not 0<=count<=horizon:
        raise ValueError("invalid registered horizon progress")
    return "FIXED_HORIZON_REVIEW_REQUIRED" if count==horizon else "PROSPECTIVE_VALIDATION_IN_PROGRESS"


def holdout_record(state):
    report, lock_ok = holdout_evidence.build_report(state)
    if not lock_ok or report["claim_status"].startswith("invalid_"):
        raise ValueError("invalid existing holdout evidence")
    progress=report["progress"]
    timing=report["confirmation_policy_timing"]
    phase=fixed_phase(progress["trusted_draws"],progress["horizon_trusted_draws"])
    if progress["full_horizon_complete"]:
        if not timing["registered_before_first_trusted_draw"]:
            phase="COMPLETED_DIAGNOSTIC_ONLY_LATE_CONFIRMATION_POLICY"
        elif report["claim_status"]=="not_confirmed_criteria_not_met":
            phase="COMPLETED_CONFIRMATION_CRITERIA_NOT_MET"
        elif report["confirmed"]:
            phase="COMPLETED_OPERATIONAL_CRITERIA_MET_REVIEW_REQUIRED"
    return {"id":"existing_holdout","phase":phase,
        "trusted_draws":progress["trusted_draws"],"horizon":progress["horizon_trusted_draws"],
        "confirmation_policy_registered_at_trusted_draws":report["confirmation_policy_registered_at_trusted_draws"],
        "strict_confirmation_policy_pre_outcome":timing["registered_before_first_trusted_draw"],
        "protocol_lock_sha256":report["protocol_lock"]["stored_sha256"],
        "original_claim_status":report["claim_status"],
        "interim_outcome_used_for_tuning":False,"automatic_promotion":False}


def recovery_record(stats, frozen):
    n=stats["verified_draws"]
    e,peak,threshold=stats["current_e_value"],stats["max_e_value"],stats["threshold"]
    if (type(n) is not int or n<0 or not all(math.isfinite(x) for x in (e,peak,threshold))
        or e<0 or peak<max(1,e) or threshold!=20 or
        stats["threshold_crossed"] is not (peak>=threshold) or
        stats["production_promotion"] is not False or
        stats["research_only"] is not True):
        raise ValueError("invalid recovery evidence")
    return {"id":"independent_recovery_707",
        "phase":"SEQUENTIAL_THRESHOLD_REACHED_REVIEW_REQUIRED" if peak>=threshold
            else "SEQUENTIAL_EVIDENCE_ACCUMULATING",
        "trusted_draws":n,"current_e_value":e,"peak_e_value":peak,
        "registered_threshold":threshold,"pending_target":stats["pending_target"],
        "pending_freeze_sha256":frozen["record_sha"],
        "original_claim_status":"threshold_reached" if peak>=threshold else "threshold_not_reached",
        "no_null_acceptance_from_low_e_value":True,"automatic_promotion":False}


def build(root, decision, index):
    root=root.resolve()
    out=root/"loto7_agent_output"
    geometry_dir=root/"research/disjoint_future_oos"
    # Snapshot all referenced evidence before running the existing validators.
    tracked = [root/"loto7.csv", *(out/n for n in evidence.FILES),
               out/"joint_set_v2_signal_oos_registry.json",
               out/"future_holdout_registry.json",
               out/"accuracy_extension_agent_registration.json",
               out/"accuracy_extension_agent_state.json",
               out/"science_recovery_v2_initial.json",
               *sorted(out.glob("science_recovery_v2_[0-9]*.json")),
               *sorted(p for p in geometry_dir.glob("*.json") if p.is_file())]
    before={str(p.relative_to(root)):sha(p) for p in tracked}
    if (decision["source_of_truth_sha256"]!=before["loto7.csv"]
        or decision["work_plan_sha256"]!=evidence.digest(decision["work_plan"])
        or not decision["no_registered_evidence_writes"] or
        decision["predictive_skill_proven"] is not False or
        any(decision["blocked_automated_actions"].values())):
        raise ValueError("invalid decision report")
    fresh_index=evidence.build(root)
    if index!=fresh_index:
        raise ValueError("shared index differs from current source snapshot")
    review=decision["shared_research_review"]
    if (review["status"]!="review_plan_ready" or
        review["input_snapshot_sha256"]!=index["input_snapshot_sha256"] or
        review["new_trials_authorized"] is not False):
        raise ValueError("decision/index mismatch")
    for node in decision["evidence_graph"]["nodes"]:
        ref=node.get("reference")
        if ref in before and before[ref]!=node["sha256"]:
            raise ValueError("decision evidence changed")
    drafts=draft_records(read(out/"research_experiment_proposals.json"),index,review)
    custodian=specialists.prospective_custodian(root)
    counts=custodian["context"]["trusted_draws_by_stream"]
    holdout=holdout_record(read(out/"future_holdout_state.json"))
    signal=read(out/"joint_set_v2_signal_oos_state.json")
    signal_reg=read(out/"joint_set_v2_signal_oos_registration.json")
    geometry_reg=read(geometry_dir/"registration.json")
    if (holdout["trusted_draws"]!=counts["existing_holdout"] or
        signal_reg["horizon_trusted_draws"]!=26 or
        signal["horizon_trusted_draws"]!=26 or
        signal_reg["promotion_role"]!="diagnostic_only" or
        signal["start_target_round"]!=signal_reg["start_target_round"]):
        raise ValueError("registered stream identity mismatch")
    streams=[holdout]
    for ident,reg,n in (
        ("joint_v2_signal",signal_reg,counts["joint_v2_signal"]),
        ("disjoint35_geometry",geometry_reg,counts["disjoint35_geometry"])):
        streams.append({"id":ident,"phase":fixed_phase(n,reg["horizon_trusted_draws"]),
            "trusted_draws":n,"horizon":reg["horizon_trusted_draws"],
            "registration_sha256":evidence.digest(reg),
            "primary_endpoint":reg["primary_endpoint"],
            "evidence_scope":"geometry_not_signal" if ident=="disjoint35_geometry" else "diagnostic_signal",
            "original_claim_status":"fixed_horizon_review_pending",
            "automatic_promotion":False})
    stats,frozen=audit_recovery(root)
    streams.append({"id":"legacy_accuracy_extension_701",
        "phase":stats["legacy_status"],"trusted_draws":0,
        "preregistration_exists":True,"original_freeze_missing":True,
        "retrospective_repair_authorized":False,"automatic_promotion":False})
    streams.append(recovery_record(stats,frozen))
    if before!={str(p.relative_to(root)):sha(p) for p in tracked}:
        raise RuntimeError("lifecycle evidence changed during read-only evaluation")
    if sorted(out.glob("science_recovery_v2_[0-9]*.json"))!=sorted(
        root/p for p in before if p.startswith("loto7_agent_output/science_recovery_v2_")
        and not p.endswith("_initial.json")):
        raise RuntimeError("recovery chain changed during lifecycle evaluation")
    return {"version":VERSION,"latest_round":decision["latest_known_draw"],
        "input_file_sha256":before,"input_snapshot_sha256":evidence.digest(before),
        "decision_report_sha256":evidence.digest(decision),
        "drafts":drafts,"registered_streams":streams,
        "draft_count":len(drafts),"registered_stream_count":len(streams),
        "new_topic_review_candidates":review["new_topic_review_candidates"],
        "new_preregistrations_created":0,"new_trials_started":0,
        "production_changed":False,"prior_registrations_changed":False,
        "scores_pooled":False,"automatic_promotion_authorized":False}


def markdown(doc):
    lines=["# Hypothesis lifecycle (read only)","",
           f"- Latest round: {doc['latest_round']}",
           f"- Drafts: {doc['draft_count']}; existing streams: {doc['registered_stream_count']}",
           f"- Evidence SHA256: {doc['input_snapshot_sha256']}","","## Drafts"]
    lines.extend(f"- {r['topic']}: {r['phase']} (not preregistered)" for r in doc["drafts"])
    lines.extend(["","## Registered streams"])
    lines.extend(f"- {r['id']}: {r['phase']} — trusted {r['trusted_draws']}"+
                 (f"/{r['horizon']}" if "horizon" in r else "") for r in doc["registered_streams"])
    lines.extend(["","No new experiment, registration, early claim or model promotion. A failed confirmation criterion does not establish the null.",""])
    return "\n".join(lines)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--repo-root",type=Path,default=Path("."))
    parser.add_argument("--out-dir",type=Path,required=True)
    args=parser.parse_args()
    root=args.repo_root.resolve()
    dest=args.out_dir.resolve()
    if dest==root or dest.is_relative_to(root/"loto7_agent_output") or dest.is_relative_to(root/"research"):
        raise ValueError("separate report directory required")
    doc=build(root,read(dest/"decision_report.json"),read(dest/"research_evidence_index.json"))
    (dest/"hypothesis_lifecycle.json").write_text(json.dumps(doc,indent=2,ensure_ascii=False,allow_nan=False)+"\n",encoding="utf-8")
    (dest/"hypothesis_lifecycle.md").write_text(markdown(doc),encoding="utf-8")
    print(json.dumps({"drafts":doc["draft_count"],"registered_streams":doc["registered_stream_count"],
                      "phases":{r["id"]:r["phase"] for r in doc["registered_streams"]}}))


if __name__=="__main__":
    main()
