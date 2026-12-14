"""Read-only, provenance-bound research reference index.

Grouping is discovery/triage only, never a claim of independent evidence,
functional equivalence, experimental approval, or authority to reuse scores.
The output contains no forecast numbers or registered prospective vectors.
"""
from __future__ import annotations
import argparse
import ast
import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path

VERSION = "research-evidence-index-v1"
FILES = (
    "research_experiment_proposals.json", "research_literature_reviews.json",
    "research_verified_publications.json", "research_application_readiness.json",
    "recursive_self_evolution_state.json", "autonomous_evolution_state.json",
    "pair_context_v2_validation.json", "future_holdout_state.json",
    "joint_set_v2_signal_oos_registration.json", "joint_set_v2_signal_oos_state.json",
    "matched_budget_null_calibration_summary.json", "source_validation.json",
    "research_cycle_guard.json",
)
# Explicit taxonomy, not semantic model equivalence. Multiple lanes may
# investigate related questions with different datasets and estimands.
LANES = {
    "calibration": ("pair_context_v2_validation.json", "joint_set_v2_signal_oos_state.json"),
    "online_evaluation": ("autonomous_evolution_state.json", "joint_set_v2_signal_oos_registration.json"),
    "anytime_evidence": ("future_holdout_state.json",),
    "distribution_shift": ("research_cycle_guard.json",),
    "selection_bias": ("matched_budget_null_calibration_summary.json", "recursive_self_evolution_state.json"),
    "ensemble": ("future_holdout_state.json",),
}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def doi_key(raw):
    if not isinstance(raw, str):
        raise ValueError("invalid DOI")
    value = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", raw.strip(), flags=re.I).lower()
    if not re.fullmatch(r"10\.\d{4,9}/\S+", value):
        raise ValueError("invalid DOI")
    return value


def expression_key(expression):
    if not isinstance(expression, str) or not expression or len(expression)>10000:
        raise ValueError("invalid expression")
    # Parse only. No evaluation, algebraic simplification or code execution.
    return digest({"family":"recursive_expression_ast_v1",
                   "ast":ast.dump(ast.parse(expression.strip(),mode="eval"),include_attributes=False)})


def candidate_groups(recursive, autonomous, current_sha):
    groups=defaultdict(list)
    members=[("champion",recursive["research_champion"])]
    members.extend((f"hall_of_fame:{i}",r) for i,r in enumerate(recursive["hall_of_fame"],1))
    for label,item in members:
        sha=item["research_data_sha256"]
        if not re.fullmatch(r"[a-f0-9]{64}",sha):
            raise ValueError("invalid candidate data fingerprint")
        key=expression_key(item["expression"])
        # Group only within the same family and dataset. Do not combine scores.
        groups[("recursive_expression",sha,key)].append(
            {"reference":label,"generation":item["generation"]})
    sha=autonomous["data_sha256"]
    if not re.fullmatch(r"[a-f0-9]{64}",sha):
        raise ValueError("invalid autonomous data fingerprint")
    for trial in autonomous["trials"]:
        key=digest({"family":"bounded_autonomous_config_v1","config":trial["config"]})
        groups[("bounded_autonomous_config",sha,key)].append(
            {"reference":trial["candidate_id"],"trial":trial["trial"]})
    return [{"family":family,"data_sha256":sha,"identity_sha256":key,
             "same_current_history":sha==current_sha,"references":refs,
             "exact_structural_match":len(refs)>1,
             "metrics_reuse_authorized":False,"independent_evidence":False}
            for (family,sha,key),refs in sorted(groups.items())]


def build(root):
    root=root.resolve()
    out=root/"loto7_agent_output"
    current_sha=hashlib.sha256((root/"loto7.csv").read_bytes()).hexdigest()
    data={}
    hashes={}
    for name in FILES:
        raw=(out/name).read_bytes()
        hashes[name]=hashlib.sha256(raw).hexdigest()
        data[name]=json.loads(raw)
        if not isinstance(data[name],dict):
            raise ValueError("invalid index input: "+name)
    source=data["source_validation.json"]
    latest=source["latest"]["round"]
    if type(latest) is not int:
        raise ValueError("invalid source round")
    proposals=data["research_experiment_proposals.json"]
    reviews=data["research_literature_reviews.json"]
    bibliography=data["research_verified_publications.json"]
    readiness=data["research_application_readiness.json"]
    if (proposals["discovery_chain_tip"]!=reviews["discovery_chain_tip"]
        or proposals["draw_history_sha256"]!=reviews["draw_history_sha256"]
        or proposals["draw_history_sha256"]!=readiness["input_draw_sha256"]
        or proposals["last_resolved_round"]!=reviews["last_resolved_round"]
        or proposals["last_resolved_round"]!=readiness["latest_round"]):
        raise ValueError("proposal/review generation mismatch")
    def unique(items,key):
        result={}
        for row in items:
            value=key(row)
            if value in result:
                raise ValueError("duplicate identity in index input")
            result[value]=row
        return result
    proposal_by_id=unique(proposals["proposals"],lambda r:r["proposal_id"])
    review_by_doi=unique(reviews["reviews"],lambda r:doi_key(r["doi"]))
    biblio_by_doi=unique(bibliography["verifications"],lambda r:doi_key(r["doi"]))
    ready_by_id=unique(readiness["application_queue"],lambda r:r["proposal_id"])
    if set(proposal_by_id)!=set(ready_by_id):
        raise ValueError("readiness/proposal identity mismatch")
    doi_refs=defaultdict(list)
    themes=[]
    for pid,proposal in sorted(proposal_by_id.items()):
        topic=proposal["topic"]
        if ready_by_id[pid]["topic"]!=topic:
            raise ValueError("readiness topic mismatch")
        keys=sorted({doi_key(d) for d in proposal["source_dois"]})
        for key in keys:
            if key not in review_by_doi:
                raise ValueError("proposal DOI absent from originating reviews")
            doi_refs[key].append(pid)
        themes.append({"proposal_id":pid,"topic":topic,"source_dois":keys,
                       "review_identity_sha256":digest({
                           "origin_draw_sha256":proposals["draw_history_sha256"],
                           "origin_round":proposals["last_resolved_round"],
                           # Conservative identity: all plan fields except its ID,
                           # normalizing the reference set only. Different controls,
                           # gates or methods remain separate review tasks.
                           "plan":{**{k:v for k,v in proposal.items()
                                      if k not in ("proposal_id","source_dois")},
                                   "source_dois":keys}}),
                       "origin_round":proposals["last_resolved_round"],
                       "origin_draw_sha256":proposals["draw_history_sha256"],
                       "historical_generation":proposals["draw_history_sha256"]!=current_sha,
                       "related_existing_evidence":[{"file":name,"sha256":hashes[name]}
                                                    for name in LANES.get(topic,())],
                       "relation":"topic_reference_only",
                       "experiment_authorized":False})
    doi_index=[]
    for key,refs in sorted(doi_refs.items()):
        b=biblio_by_doi.get(key,{})
        doi_index.append({"doi":key,"proposal_ids":refs,"shared_reference":len(refs)>1,
            "bibliography_record_status":b.get("status","not_recorded"),
            "bibliography_generation":bibliography["latest_round"],
            "bibliography_checked_at_utc":b.get("last_checked_at_utc"),
            "full_text_or_method_validity_inferred":False,"predictive_edge_inferred":False})
    candidates=candidate_groups(data["recursive_self_evolution_state.json"],
                                data["autonomous_evolution_state.json"],current_sha)
    # Hash the exact source bytes, not just the extracted values.
    # Existing intelligence-core validation remains the authority for those
    # source artifacts; this index does not authenticate them independently.
    return {"version":VERSION,"scope":"read_only_reference_and_structural_identity_index",
            "draw_sha256":current_sha,"latest_recorded_source_round":latest,
            "input_file_sha256":hashes,"input_snapshot_sha256":digest(hashes),
            "counts":{"proposals":len(themes),"unique_proposal_dois":len(doi_index),
                      "shared_proposal_dois":sum(r["shared_reference"] for r in doi_index),
                      "candidate_references":sum(len(r["references"]) for r in candidates),
                      "candidate_identity_groups":len(candidates),
                      "repeated_candidate_groups":sum(r["exact_structural_match"] for r in candidates)},
            "themes":themes,"doi_index":doi_index,"candidate_identity_groups":candidates,
            "reuse_policy":{"reference_lookup":True,"score_pooling":False,
                            "skip_independent_validation":False,"new_trials_authorized":False,
                            "production_change_authorized":False,"registered_protocol_change_authorized":False}}


def markdown(doc):
    lines=["# Cross-agent research reference index", "",
           f"- Latest recorded round: {doc['latest_recorded_source_round']}",
           f"- Input snapshot SHA256: {doc['input_snapshot_sha256']}", ""]
    lines += [f"- {k}: {v}" for k,v in doc["counts"].items()]
    lines += ["","## Shared literature references"]
    lines += [f"- {r['doi']}: {', '.join(r['proposal_ids'])}" for r in doc["doi_index"] if r["shared_reference"]]
    lines += ["","## Exact within-family candidate structural matches"]
    lines += [f"- {r['family']} / {r['identity_sha256']}: {len(r['references'])} references"
              for r in doc["candidate_identity_groups"] if r["exact_structural_match"]]
    lines += ["","Index is reference-only. No pooled scores, model adoption, experiment approval or skipped prospective validation.",""]
    return "\n".join(lines)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--repo-root",type=Path,default=Path("."))
    parser.add_argument("--out-dir",type=Path,required=True)
    args=parser.parse_args()
    root=args.repo_root.resolve()
    destination=args.out_dir.resolve()
    if destination==root or destination.is_relative_to(root/"loto7_agent_output") or destination.is_relative_to(root/"research"):
        raise ValueError("index must be written to a separate research-output directory")
    doc=build(root)
    destination.mkdir(parents=True,exist_ok=True)
    (destination/"research_evidence_index.json").write_text(json.dumps(doc,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    (destination/"research_evidence_index.md").write_text(markdown(doc),encoding="utf-8")
    print(json.dumps(doc["counts"],sort_keys=True))


if __name__=="__main__":
    main()
