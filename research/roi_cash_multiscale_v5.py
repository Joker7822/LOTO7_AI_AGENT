"""Research-only v5: multi-horizon interaction screening and bounded cycle search.

Identical 35 labels, 5 disjoint tickets. No new production policy or forecasts.
All fit/selection uses only the explicitly supplied preceding draw prefix.
"""
from itertools import combinations, product
import numpy as np
from balanced_uniform_portfolio import validate_portfolio
from research.roi_cash_agent_v2 import CashAgentConfig,_validate_inputs,_public_cash
from research.roi_cash_robust_v3 import refine,ROUND_CAP_YEN
from research.roi_cash_cooccurrence_v4 import interaction_weights,ticket_score,refine_cooccurrence

VERSION="research-multiscale-cycle-combination-v5"
WINDOWS=(52,104,208)
MIN_HISTORY=208
SHORTLIST=64
MAX_STEPS=2
MIN_GAIN=1e-6


def moves():
    """Exactly 490 two-ticket swaps and 6860 three-ticket directed cycles."""
    pairs=[]
    cycles=[]
    for a,b in combinations(range(5),2):
        for i,j in product(range(7),repeat=2):
            pairs.append((7*a+i,7*b+j))
    for a,b,c in combinations(range(5),3):
        for i,j,k in product(range(7),repeat=3):
            x,y,z=7*a+i,7*b+j,7*c+k
            cycles.extend(((x,y,z),(x,z,y)))
    return np.asarray(pairs,dtype=int),np.asarray(cycles,dtype=int)

PAIRS,CYCLES=moves()


def neighbours(assigned):
    """Keep ticket positions fixed; no duplicate selected labels."""
    a=np.asarray(assigned,dtype=int).reshape(35)
    out=np.broadcast_to(a,(len(PAIRS)+len(CYCLES),35)).copy()
    for offset,indices in ((0,PAIRS),(len(PAIRS),CYCLES)):
        r=np.arange(offset,offset+len(indices))[:,None]
        out[r,indices]=a[np.roll(indices,1,axis=1)]
    return out


def interaction_scores(layouts,weights):
    a=np.asarray(layouts,dtype=int).reshape(-1,5,7)
    return ticket_score(a.reshape(-1,7),weights).reshape(-1,5).sum(axis=1)


def prior_metrics(layouts,h,b,p):
    g=np.asarray(layouts,dtype=int).reshape(-1,5,7)
    hits=h[:,g].sum(axis=-1).transpose(1,2,0)
    bonus=b[:,g].sum(axis=-1).transpose(1,2,0)
    cash=_public_cash(hits.reshape(-1,len(h)),bonus.reshape(-1,len(h)),p,ROUND_CAP_YEN)
    capped=np.minimum(cash.reshape(-1,5,len(h)).sum(axis=1),ROUND_CAP_YEN)
    max_hits=hits.max(axis=1)
    # Separate blocks for cash/3+/4+; nested horizon scores are NOT independent.
    blocks=[]
    for sl in (slice(0,52),slice(52,104)):
        blocks.extend((capped[:,sl].sum(axis=1),(max_hits[:,sl]>=3).sum(axis=1),
                       (max_hits[:,sl]>=4).sum(axis=1)))
    return np.stack(blocks,axis=1)


def refine_multiscale(history,bonus,payouts,ranking,*,start=None):
    h,b,p=_validate_inputs(history,bonus,payouts,ranking,CashAgentConfig(lookback=MIN_HISTORY,min_history=MIN_HISTORY))
    if len(h)!=MIN_HISTORY:
        raise ValueError("v5 requires 208 preceding draws")
    if start is None:
        robust,_=refine(history,bonus,payouts,ranking)
        start,_=refine_cooccurrence(history,bonus,payouts,ranking,start=robust)
    validate_portfolio(start)
    if sorted(n for t in start for n in t)!=sorted(ranking[:35]):
        raise ValueError("v5 starting labels differ from ranking")
    weights=[interaction_weights(h[-w:]) for w in WINDOWS]
    a=np.asarray(start,dtype=int).reshape(35)-1
    changes=[]
    for _ in range(MAX_STEPS):
        current=prior_metrics(a[None,:],h[-104:],b[-104:],p[-104:])[0]
        if not np.isfinite(current).all():
            break
        candidates=neighbours(a)
        gains=np.stack([interaction_scores(candidates,w)-interaction_scores(a[None,:],w)[0] for w in weights],axis=1)
        # Require positive gains at all three nested horizons. Rank by weakest
        # gain, not the strongest fitted effect. No independence claim.
        merit=gains.min(axis=1)
        eligible=np.flatnonzero(np.isfinite(merit)&(merit>MIN_GAIN))
        if not len(eligible):
            break
        order=eligible[np.lexsort((eligible,-merit[eligible]))][:SHORTLIST]
        trial=prior_metrics(candidates[order],h[-104:],b[-104:],p[-104:])
        good=np.flatnonzero(np.isfinite(trial).all(axis=1)&(trial>=current).all(axis=1))
        if not len(good):
            break
        idx=int(order[good[0]])
        a=candidates[idx].copy()
        changes.append({"kind":"swap" if idx<len(PAIRS) else "cycle",
                        "horizon_gains":gains[idx].tolist()})
    tickets=[tuple(sorted((r+1).tolist())) for r in a.reshape(5,7)]
    validate_portfolio(tickets)
    if sorted(n for t in tickets for n in t)!=sorted(ranking[:35]):
        raise AssertionError("v5 changed selected labels")
    return tickets,{"version":VERSION,"steps":len(changes),"moves":changes,
                    "history_rows":len(history),"production_changed":False}
