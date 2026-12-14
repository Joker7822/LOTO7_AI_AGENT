import pytest
from research_hypothesis_lifecycle import fixed_phase, recovery_record, holdout_record, draft_records


def test_fixed_horizon_never_interprets_partial_count_as_confirmation():
    assert fixed_phase(14,26)=="PROSPECTIVE_VALIDATION_IN_PROGRESS"
    assert fixed_phase(26,26)=="FIXED_HORIZON_REVIEW_REQUIRED"
    with pytest.raises(ValueError):
        fixed_phase(27,26)


def test_recovery_below_threshold_is_not_null_acceptance():
    stats={"verified_draws":1,"current_e_value":0.997,"max_e_value":1,
        "threshold":20,"threshold_crossed":False,"production_promotion":False,
        "research_only":True,"pending_target":708}
    r=recovery_record(stats,{"record_sha":"a"*64})
    assert r["phase"]=="SEQUENTIAL_EVIDENCE_ACCUMULATING"
    assert r["no_null_acceptance_from_low_e_value"]
    with pytest.raises(ValueError):
        recovery_record({**stats,"threshold_crossed":True},{"record_sha":"a"*64})


def test_holdout_late_policy_never_becomes_confirmatory(monkeypatch):
    import research_hypothesis_lifecycle as life
    report={"progress":{"trusted_draws":26,"horizon_trusted_draws":26,"full_horizon_complete":True},
        "confirmation_policy_timing":{"registered_before_first_trusted_draw":False},
        "confirmation_policy_registered_at_trusted_draws":4,"protocol_lock":{"stored_sha256":"a"*64},
        "claim_status":"not_confirmed_policy_registration_not_pre_outcome","confirmed":False}
    monkeypatch.setattr(life.holdout_evidence,"build_report",lambda s:(report,True))
    assert holdout_record({})["phase"]=="COMPLETED_DIAGNOSTIC_ONLY_LATE_CONFIRMATION_POLICY"


def test_draft_hash_does_not_authorize_preregistration():
    p={"proposal_id":"p","topic":"calibration","hypothesis":"test",
        "design":"review","primary_metric":"log score","baseline":"uniform",
        "required_controls":[],"stop_conditions":[],"critical_risk":"selection",
        **{k:False for k in ("experiment_approved","code_execution_authorized",
          "new_trial_budget_granted","future_oos_registration_created","production_promotion_authorized")}}
    idx={"themes":[{"proposal_id":"p","topic":"calibration","experiment_authorized":False,
        "review_identity_sha256":"b"*64,"origin_draw_sha256":"a"*64,"origin_round":700}]}
    review={"theme_queue":[{"proposal_ids":["p"],"experiment_authorized":False,"stage":"verify_bibliographic_identity"}]}
    r=draft_records({"proposals":[p]},idx,review)[0]
    assert r["phase"]=="DRAFT_BIBLIOGRAPHY_REVIEW"
    assert r["preregistered"] is False
    assert r["experiment_authorized"] is False
    with pytest.raises(ValueError):
        draft_records({"proposals":[{**p,"future_oos_registration_created":True}]},idx,review)
