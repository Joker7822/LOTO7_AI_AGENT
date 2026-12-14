from copy import deepcopy
import pytest
import research_meta_feedback as meta
from research_evidence_index import digest


def fixture():
    sha="a"*64
    def summary(version,obj,score):
        return {"data_sha256":sha,"independent_evidence":False,"promotion_eligible":False,
            "model_version":version,"evaluated_rounds":607,"min_train":100,"pool_size":350,"random_reps":8,
            "feedback_objective":obj,"windows":{"full":{"max_hits":score},"120":{"score":score}}}
    c,i=summary("c",-0.1,0),summary("i",0.2,2)
    accepted,decision=meta.research_feedback.decide_accept(c,i)
    p={"proposal_id":"p","topic":"calibration"}
    data=dict(zip(meta.FILES,[
        {"data_sha256":sha,"independent_evidence":False,"production_promotion_eligible":False,
         "replayed":True,"candidate_version":"c","incumbent_version":"i",
         "candidate_summary":c,"incumbent_summary":i,"candidate_accepted":accepted,"decision":decision},
        {"data_sha256":sha,"mode":"WAIT_FOR_NEW_DATA","search_enabled":False,
         "reasons":["plateau"],"signal_trials_this_data":600,"generations_since_parent_change":300},
        {"data_sha256":sha,"empirical_tail_p_vs_matched_null_search":0.46,
         "calibration_complete":True,"completed_worlds":64,"target_worlds":64,
         "matched_signal_trial_budget":600,"independent_evidence":False,"production_promotion_eligible":False},
        {"data_sha256":sha,"int8_corrupted_cooccurrence_cells":27,"int64_corrupted_cooccurrence_cells":0,
         "historical_mean_log_delta_v2_minus_v1":-0.65,"independent_evidence":False,"prospective_edge_confirmed":False},
        {"data_sha256":sha,"trials":[]},{"proposals":[p]}]))
    life={"drafts":[{"id":"p","draft_sha256":digest(p),"preregistered":False,"experiment_authorized":False}],
          "registered_streams":[{"id":"legacy_accuracy_extension_701","original_freeze_missing":True,"phase":"BLOCKED"},
          {"id":"existing_holdout","strict_confirmation_policy_pre_outcome":False,
           "confirmation_policy_registered_at_trusted_draws":4,"current_e_value":0.1}]}
    return data,sha,life


def test_negative_research_results_create_checks_not_model_changes():
    data,sha,life=fixture()
    before=deepcopy((data,life))
    r=meta.derive(data,sha,life)
    ids={x["id"] for x in r["lessons"]}
    assert {"OBJECTIVE_REGRESSION","MATCHED_NULL_NOT_DISTINGUISHED","NUMERICAL_FIX_NOT_SKILL",
            "SEARCH_PLATEAU","PREFREEZE_MISSING","LATE_CONFIRMATION_POLICY"}<=ids
    assert r["new_trials_started"]==0
    assert set(r["next_hypothesis_design_reviews"][0]["review_check_ids"])==ids
    assert (data,life)==before


def test_interim_outcomes_never_change_review_policy():
    data,sha,life=fixture()
    r=meta.derive(data,sha,life)
    life["registered_streams"][1]["current_e_value"]=1000
    life["registered_streams"][1]["trusted_draws"]=25
    assert r==meta.derive(data,sha,life)


def test_stale_inputs_are_not_current_lessons():
    data,sha,life=fixture()
    data[meta.FILES[0]]["data_sha256"]="b"*64
    r=meta.derive(data,sha,life)
    assert meta.FILES[0] in r["stale_historical_inputs"]
    assert "OBJECTIVE_REGRESSION" not in {x["id"] for x in r["lessons"]}


def test_forged_feedback_or_changed_draft_fails_closed():
    data,sha,life=fixture()
    data[meta.FILES[0]]["candidate_accepted"]=True
    with pytest.raises(ValueError):
        meta.derive(data,sha,life)
    data,sha,life=fixture()
    life["drafts"][0]["draft_sha256"]="b"*64
    with pytest.raises(ValueError):
        meta.derive(data,sha,life)
