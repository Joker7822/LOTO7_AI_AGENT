"""Shared review scheduling; no actual experiment execution or model selection."""
from __future__ import annotations
import re
from collections import defaultdict

# Policy priorities reflect methodological review needs, not observed returns.
TOPIC_PRIORITY = {"selection_bias":60,"calibration":55,"anytime_evidence":50,
                  "online_evaluation":45,"distribution_shift":40,"ensemble":35}


def prioritize(index, scholarly, feed, trusted):
    if (index["draw_sha256"]!=scholarly["source"]["sha256"]
            or index["latest_recorded_source_round"]!=scholarly["source"]["round"]
            or not all(scholarly["quality_checks"].get(k) is True for k in
                       ("audit_chain_verified","metadata_lineage_verified","bibliography_statuses_reconciled"))):
        raise ValueError("shared review requires matching validated scholarly evidence")
    policy=index["reuse_policy"]
    if policy.get("reference_lookup") is not True or any(v is not False for k,v in policy.items() if k!="reference_lookup"):
        raise ValueError("unsafe index permissions")
    handoffs={}
    for h in scholarly["practical_handoffs"]:
        pid=h["blocked_research_protocol"]
        if pid in handoffs or h["experiment_authorized"] is not False or h["production_promotion_allowed"] is not False:
            raise ValueError("invalid scholarly review authorization")
        handoffs[pid]=h
    themes=index["themes"]
    if len({t["proposal_id"] for t in themes})!=len(themes) or {t["proposal_id"] for t in themes}!=set(handoffs):
        raise ValueError("index and validated proposal identities disagree")
    refs=defaultdict(set)
    grouped=defaultdict(list)
    for t in themes:
        pid=t["proposal_id"]
        h=handoffs[pid]
        if t["topic"]!=h["topic"] or t["experiment_authorized"] is not False:
            raise ValueError("invalid topic or authorization")
        key=t["review_identity_sha256"]
        if not re.fullmatch(r"[0-9a-f]{64}",key):
            raise ValueError("missing exact plan identity")
        for doi in set(t["source_dois"]):
            refs[doi].add(pid)
        # Even identical plans cannot share a review if their validated
        # handoff status differs. Keep distinct protocols/epochs separate.
        grouped[(key,t["topic"],t["origin_draw_sha256"],h["handoff_priority"],h["review_stage"])].append(t)
    indexed={}
    for d in index["doi_index"]:
        doi=d["doi"]
        if doi in indexed or set(d["proposal_ids"])!=refs.get(doi,set()):
            raise ValueError("incomplete or inconsistent shared reference index")
        indexed[doi]=d
    if set(indexed)!=set(refs):
        raise ValueError("missing shared references")
    # One lookup task per DOI, shared across all dependent plans. The index
    # status is only a recorded hint: never declare a verification complete
    # or waive any required refresh from metadata alone.
    queue=[]
    for doi,pids in sorted(refs.items()):
        entry=indexed[doi]
        needs=any(handoffs[p]["handoff_priority"]=="verify_bibliographic_identity" for p in pids)
        queue.append({"doi":doi,"dependent_proposal_ids":sorted(pids),
            "stage":"verify_or_refresh_identity" if needs else "review_existing_identity_evidence",
            "priority":(100 if needs else 50)+len(pids),
            "recorded_status":entry["bibliography_record_status"],
            "verification_waived":False})
    queue.sort(key=lambda r:(-r["priority"],r["doi"]))
    theme_queue=[]
    for key,group in grouped.items():
        pid=min(t["proposal_id"] for t in group)
        topic=key[1]
        h=handoffs[pid]
        stage=h["handoff_priority"]
        priority=TOPIC_PRIORITY.get(topic,20)
        if stage=="verify_bibliographic_identity":
            priority+=100
        # Related existing evidence is a review shortcut, not equivalence.
        theme_queue.append({"proposal_ids":sorted(t["proposal_id"] for t in group),
            "representative_proposal_id":pid,"topic":topic,"review_identity_sha256":key[0],
            "stage":stage,"priority":priority,
            "reference_dependencies":sorted(set(d for t in group for d in t["source_dois"])),
            "historical_generation":any(t["historical_generation"] for t in group),
            "existing_evidence_references":sorted(set(e["file"] for t in group for e in t["related_existing_evidence"])),
            "experiment_authorized":False,"execution_suppressed":False})
    theme_queue.sort(key=lambda r:(-r["priority"],r["topic"],r["representative_proposal_id"]))
    existing={t["topic"] for t in themes}
    # Only locally supported new topics from the verified metadata projection.
    # Not a new experimental protocol and not a score-based model promotion.
    leads=sorted(set(feed.get("priority_topics_for_human_review",[]))&set(TOPIC_PRIORITY)-existing) if (
        feed.get("model_change_authorized") is False and
        feed.get("source_identity_only_not_methodology_validated") is True and
        feed.get("status") in ("fresh_metadata_review_candidates","previously_verified_review_candidates")) else []
    return {"status":"review_plan_ready","input_snapshot_sha256":index["input_snapshot_sha256"],
        "draw_trusted":trusted is True,"research_mode":scholarly["quality_checks"]["research_budget_mode"],
        "reference_queue":queue,"theme_queue":theme_queue,
        "duplicate_reference_tasks_avoided":sum(len(p) for p in refs.values())-len(queue),
        "duplicate_plan_reviews_grouped":len(themes)-len(theme_queue),
        "new_topic_review_candidates":leads,
        "new_trials_authorized":False,"production_change_authorized":False,
        "independent_oos_unchanged":True,"historical_scores_pooled":False,
        "scope":"advisory_review_tasks_only_no_experiment_execution"}
