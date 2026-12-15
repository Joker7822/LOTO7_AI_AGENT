import numpy as np
import pytest
from research.roi_cash_multiscale_v5 import (
    PAIRS,CYCLES,neighbours,prior_metrics,refine_multiscale,interaction_scores,
    MIN_HISTORY,WINDOWS,MAX_STEPS,
)
from research.roi_cash_cooccurrence_v4 import interaction_weights
from research.roi_cash_multiscale_v5_replay import summarize,ARMS,compare_v4_v5_cash_risk
from test_roi_cash_agent_v2 import sample,ranking


def test_complete_two_and_three_ticket_neighbourhood():
    a=np.arange(35)
    ns=neighbours(a)
    assert len(PAIRS)==490 and len(CYCLES)==6860
    assert ns.shape==(7350,35)
    assert len(np.unique(ns,axis=0))==7350
    assert np.all(np.sort(ns,axis=1)==a)
    assert np.all((ns[:490]!=a).sum(axis=1)==2)
    assert np.all((ns[490:]!=a).sum(axis=1)==3)
    assert all(len(set(x//7))==3 for x in CYCLES)


def test_deterministic_conservative_multi_horizon():
    h,b,p=sample(MIN_HISTORY)
    rank=ranking()
    start=[tuple(rank[i:i+7]) for i in range(0,35,7)]
    a,meta=refine_multiscale(h,b,p,rank,start=start)
    assert (a,meta)==refine_multiscale(h,b,p,rank,start=start)
    assert sorted(n for t in a for n in t)==list(range(1,36))
    assert 0<=meta["steps"]<=MAX_STEPS
    before=np.asarray(start).reshape(1,35)-1
    after=np.asarray(a).reshape(1,35)-1
    assert np.all(prior_metrics(after,h[-104:],b[-104:],p[-104:])>=prior_metrics(before,h[-104:],b[-104:],p[-104:]))
    for w in WINDOWS:
        weights=interaction_weights(h[-w:])
        assert interaction_scores(after,weights)[0]>=interaction_scores(before,weights)[0]-1e-10


def test_latest_208_only_and_cold_start_rejected():
    h,b,p=sample(209)
    start=[tuple(range(i+1,i+8)) for i in range(0,35,7)]
    a,_=refine_multiscale(h,b,p,ranking(),start=start)
    z,_=refine_multiscale(h[1:],b[1:],p[1:],ranking(),start=start)
    assert a==z
    with pytest.raises(ValueError):
        refine_multiscale(h[:207],b[:207],p[:207],ranking(),start=start)


def test_cash_missing_suppresses_roi():
    r={"round":705,"steps":0,"cycles":0}
    for arm in ARMS:
        r[arm]={"cash":None if arm=="v5" else 1000,"three_plus":0,"four_plus":0,"max_hits":2}
    s=summarize([r])
    assert s["arms"]["v5"]["roi"] is None and s["comparisons"]["v4"]["delta_yen"] is None


def test_v4_v5_cash_risk_keeps_full_cost_and_does_not_authorize_promotion():
    records = [{"round": 209+i, "v4": {"cash": 1000}, "v5": {"cash": 1000}}
               for i in range(125)]
    records[0]["v5"]["cash"] = 10000
    report = compare_v4_v5_cash_risk(records)
    assert report["reference_cost_yen_per_arm"] == 125*1500
    assert report["arms"]["v4"]["max_peak_to_trough_net_drawdown_yen"] == 125*500
    assert report["arms"]["v5"]["largest_draw_payout_yen"] == 10000
    assert report["arms"]["v5"]["roi_without_largest_draw_payout"] == 124000/(125*1500)
    assert report["v5_minus_v4_without_top_four_positive_yen"] == 0
    assert report["positive_complete_blocks"] == 1
    assert report["complete_blocks"] == 1
    assert report["authorizes_promotion"] is False
    assert report == compare_v4_v5_cash_risk(records)


def test_v4_v5_cash_risk_rejects_invalid_or_gapped_evidence():
    r = {"round": 209, "v4": {"cash": 0}, "v5": {"cash": None}}
    assert compare_v4_v5_cash_risk([r])["status"] == "incomplete_payouts"
    for value in (-1, True, 0.5):
        with pytest.raises(ValueError, match="invalid portfolio payout"):
            compare_v4_v5_cash_risk([{**r, "v5": {"cash": value}}])
    with pytest.raises(ValueError, match="consecutive"):
        compare_v4_v5_cash_risk([r, {**r, "round": 211}])
    assert compare_v4_v5_cash_risk([])["status"] == "insufficient_history"


def test_identical_v4_v5_has_zero_paired_delta_in_both_interval_endpoints():
    records = [{"round": 209+i, "v4": {"cash": i*100}, "v5": {"cash": i*100}}
               for i in range(12)]
    result = compare_v4_v5_cash_risk(records)
    assert result["v5_minus_v4_roi_percentage_points"] == 0
    assert result["paired_resampling"]["central_95_percent_resampling_interval"]["roi_delta"] == [0, 0]
