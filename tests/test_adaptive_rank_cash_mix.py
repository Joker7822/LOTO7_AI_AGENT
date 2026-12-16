import copy

import pytest

from research.adaptive_rank_cash_mix import (
    ARMS, MIN_OBSERVATIONS, WINDOW, choose_mix, weighted_rank,
    freeze_mix_arms, summarize_mix, mix_report,
)
from research.rank_cash_factorial import blend_portfolios
from research.ranking_selection_diagnostics import frequency_ranking, equal_rank_blend
from research.roi_cash_robust_v3 import refine
from research.roi_cash_cooccurrence_v4 import refine_cooccurrence
from test_roi_cash_agent_v2 import sample, ranking


def test_rank_endpoints_and_equal_blend():
    a = ranking()
    b = list(reversed(a))
    assert weighted_rank(a,b,100) == a
    assert weighted_rank(a,b,0) == b
    assert weighted_rank(a,b,50) == equal_rank_blend(a,b)
    for w in (75,25):
        assert sorted(weighted_rank(a,b,w)) == a
    with pytest.raises(ValueError, match="unregistered"):
        weighted_rank(a,b,60)
    with pytest.raises(ValueError, match="complete rankings"):
        weighted_rank(a,b[:-1],50)


def test_frozen_mix_controls_and_future_isolation():
    h,b,p = sample(105)
    def frozen():
        x,y,z = h[:-1],b[:-1],p[:-1]
        a = ranking()
        start,_ = refine(x,y,z,a)
        base,_ = refine_cooccurrence(x,y,z,a,start=start)
        blend,_,optimized = blend_portfolios(x,y,z,a)
        ranks,tickets = freeze_mix_arms(x,y,z,a,base,blend,optimized)
        assert tickets["R100"] == base and tickets["R50"] == optimized
        assert ranks["R0"] == frequency_ranking(x)
        for arm in ARMS:
            assert len(tickets[arm]) == 5
            assert all(len(t) == 7 for t in tickets[arm])
            assert sorted(n for t in tickets[arm] for n in t) == sorted(ranks[arm][:35])
        return ranks,tickets
    original = frozen()
    h[-1] = b[-1] = p[-1] = 0
    assert frozen() == original


def test_selector_caps_rare_large_payout_and_rejects_future():
    rows = [{"round": i, **{arm: {"cash": 0} for arm in ARMS}}
            for i in range(105,105+MIN_OBSERVATIONS)]
    for row in rows:
        row["R75"]["cash"] = 200
    rows[0]["R100"]["cash"] = 700000
    target = 105+MIN_OBSERVATIONS
    assert choose_mix(rows[:-1],target-1)["arm"] == "R100"
    selected = choose_mix(rows,target)
    assert selected["arm"] == "R75"
    assert selected["capped_payout_yen"]["R100"] == 6000
    assert selected["last_prior_round"] == target-1
    with pytest.raises(ValueError,match="strictly prior"):
        choose_mix(rows,target-1)
    rows[-1]["R75"]["cash"] = None
    assert choose_mix(rows,target)["reason"] == "incomplete_prior_payouts"


def test_selector_window_and_ties():
    rows = [{"round": i, **{arm: {"cash": 0} for arm in ARMS}}
            for i in range(105,105+WINDOW+1)]
    rows[0]["R0"]["cash"] = 9000
    assert choose_mix(rows,105+WINDOW+1)["arm"] == "R100"


def test_report_replays_selection_and_keeps_full_cost():
    records=[]
    for i in range(105,105+MIN_OBSERVATIONS+8):
        choice=choose_mix(records,i)
        row={"round":i,"selection":choice,
             **{arm:{"cash":200 if arm=="R75" else 0} for arm in ARMS}}
        row["adaptive"]=row[choice["arm"]].copy()
        records.append(row)
    report=mix_report(records)
    active=report["periods"]["after_warmup"]
    assert active["draws"] == 8
    assert active["selected_counts"]["R75"] == 8
    assert active["reference_cost_yen_per_arm"] == 12000
    assert active["arms"]["adaptive"]["payout_yen"] == 1600
    assert active["comparisons_vs_R100"]["adaptive"]["delta_yen"] == 1600
    assert report["authorizes_promotion"] is False
    altered=copy.deepcopy(records)
    altered[-1]["selection"]["arm"]="R0"
    with pytest.raises(ValueError,match="strictly prior evidence"):
        mix_report(altered)
    altered=copy.deepcopy(records)
    altered[-1]["adaptive"]["cash"]=100
    with pytest.raises(ValueError,match="frozen selection"):
        summarize_mix(altered)
