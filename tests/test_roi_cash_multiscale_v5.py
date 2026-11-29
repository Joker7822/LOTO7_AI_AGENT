import numpy as np
import pytest
from research.roi_cash_multiscale_v5 import (
    PAIRS,CYCLES,neighbours,prior_metrics,refine_multiscale,interaction_scores,
    MIN_HISTORY,WINDOWS,MAX_STEPS,
)
from research.roi_cash_cooccurrence_v4 import interaction_weights
from research.roi_cash_multiscale_v5_replay import summarize,ARMS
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
