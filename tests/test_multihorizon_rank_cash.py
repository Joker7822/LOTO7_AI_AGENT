import copy

import pytest

from research.adaptive_rank_cash_mix import ARMS
from research.multihorizon_rank_cash import (
    MIN_HISTORY, COMPARED, choose_consensus, holm, summarize, consensus_report,
    family_audit,
)


def rows(n=MIN_HISTORY):
    return [{"round": 105+i, **{a: {"cash": 0} for a in ARMS}} for i in range(n)]


def test_consensus_agrees_only_after_full_window():
    prior = rows()
    for r in prior:
        r["R25"]["cash"] = 200
    target = 105+MIN_HISTORY
    assert choose_consensus(prior[:-1],target-1)["reason"] == "warmup"
    decision = choose_consensus(prior,target)
    assert decision["arm"] == "R25"
    assert decision["winners"] == {"26":"R25","52":"R25","120":"R25"}
    assert decision["last_prior_round"] == target-1
    with pytest.raises(ValueError,match="strictly prior"):
        choose_consensus(prior,target-1)
    for r in prior[-26:]:
        r["R50"]["cash"] = 300
    decision = choose_consensus(prior,target)
    assert decision["arm"] == "R100"
    assert decision["reason"] == "disagreement_fallback"


def test_capped_payout_missing_data_and_ties():
    prior = rows()
    target = 105+MIN_HISTORY
    assert choose_consensus(prior,target)["arm"] == "R100"
    prior[-1]["R75"]["cash"] = 700000
    assert choose_consensus(prior,target)["capped_payout_yen"]["120"]["R75"] == 6000
    prior[-1]["R75"]["cash"] = None
    assert choose_consensus(prior,target)["reason"] == "incomplete_prior_payouts"
    prior[-1]["R75"]["cash"] = -1
    with pytest.raises(ValueError,match="invalid rank mix payout"):
        choose_consensus(prior,target)


def test_holm_stepdown_monotonic_and_bounded():
    assert holm({"a":.01,"b":.03,"c":.04,"d":.99}) == pytest.approx(
        {"a":.04,"b":.09,"c":.09,"d":.99})
    assert holm({"a":.8,"b":.9}) == {"a":1.0,"b":1.0}
    with pytest.raises(ValueError,match="invalid p-value"):
        holm({"a":-0.01})


def test_consensus_report_and_family_reconstruct_prior_decisions():
    records=[]
    for i in range(105,105+MIN_HISTORY+16):
        choice=choose_consensus(records,i)
        r={"round":i,"consensus_selection":choice,
           **{a:{"cash":200 if a=="R25" else 0} for a in ARMS}}
        r["adaptive"]=r["R100"].copy()
        r["consensus"]=r[choice["arm"]].copy()
        records.append(r)
    report=consensus_report(records)
    active=report["periods"]["after_common_warmup"]
    assert active["draws"] == 16
    assert active["selected_counts"]["R25"] == 16
    assert active["reference_cost_yen_per_arm"] == 24000
    assert active["consensus_minus_adaptive_yen"] == 3200
    assert set(report["multiplicity"]["holm_adjusted_p"]) == set(COMPARED)
    assert report["authorizes_promotion"] is False
    changed=copy.deepcopy(records)
    changed[-1]["consensus_selection"]["arm"]="R0"
    with pytest.raises(ValueError,match="prior evidence"):
        consensus_report(changed)
    changed=copy.deepcopy(records)
    changed[-1]["consensus"]["cash"]=500
    with pytest.raises(ValueError,match="frozen arm"):
        summarize(changed)
    assert family_audit([])["status"] == "insufficient_history"
