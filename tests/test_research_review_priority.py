from copy import deepcopy
import pytest
from research_review_priority import prioritize


def fixture():
    sha="a"*64
    themes=[dict(proposal_id=p,topic="calibration",source_dois=["10.1234/a"],
                 review_identity_sha256="b"*64,origin_draw_sha256=sha,historical_generation=False,
                 related_existing_evidence=[],experiment_authorized=False) for p in ("p1","p2")]
    idx=dict(draw_sha256=sha,latest_recorded_source_round=707,input_snapshot_sha256=sha,
             reuse_policy={"reference_lookup":True,"new_trials_authorized":False},
             themes=themes,doi_index=[dict(doi="10.1234/a",proposal_ids=["p1","p2"],bibliography_record_status="not_recorded")])
    scholarly=dict(source={"sha256":sha,"round":707},quality_checks={
        "audit_chain_verified":True,"metadata_lineage_verified":True,
        "bibliography_statuses_reconciled":True,"research_budget_mode":"WAIT_FOR_NEW_DATA"},
        practical_handoffs=[dict(blocked_research_protocol=p,topic="calibration",
            experiment_authorized=False,production_promotion_allowed=False,
            handoff_priority="verify_bibliographic_identity",review_stage="pending") for p in ("p1","p2")])
    return idx,scholarly


def test_shared_reference_and_exact_review_grouping():
    idx,s=fixture()
    r=prioritize(idx,s,{},True)
    assert r["duplicate_reference_tasks_avoided"]==1
    assert r["duplicate_plan_reviews_grouped"]==1
    assert r["reference_queue"][0]["dependent_proposal_ids"]==["p1","p2"]
    assert r["reference_queue"][0]["verification_waived"] is False
    assert r["theme_queue"][0]["proposal_ids"]==["p1","p2"]
    assert not r["new_trials_authorized"]


def test_different_method_or_gate_stays_separate():
    idx,s=fixture()
    idx["themes"][1]["review_identity_sha256"]="c"*64
    assert prioritize(idx,s,{},True)["duplicate_plan_reviews_grouped"]==0
    idx["themes"][1]["review_identity_sha256"]="b"*64
    s["practical_handoffs"][1]["review_stage"]="different"
    assert prioritize(idx,s,{},True)["duplicate_plan_reviews_grouped"]==0


def test_untrusted_metadata_cannot_change_review_authority():
    idx,s=fixture()
    r=prioritize(idx,s,{"priority_topics_for_human_review":["selection_bias"]},False)
    assert not r["draw_trusted"]
    assert r["new_topic_review_candidates"]==[]
    assert r["independent_oos_unchanged"]
    bad=deepcopy(s)
    bad["practical_handoffs"][0]["experiment_authorized"]=True
    with pytest.raises(ValueError):
        prioritize(idx,bad,{},True)
    idx["doi_index"][0]["proposal_ids"]=["p1"]
    with pytest.raises(ValueError):
        prioritize(idx,s,{},True)


def test_verified_new_topic_is_review_candidate_only():
    idx,s=fixture()
    feed={"priority_topics_for_human_review":["calibration","selection_bias","unknown"],
          "model_change_authorized":False,"source_identity_only_not_methodology_validated":True,
          "status":"fresh_metadata_review_candidates"}
    r=prioritize(idx,s,feed,True)
    assert r["new_topic_review_candidates"]==["selection_bias"]
    assert not r["production_change_authorized"]
