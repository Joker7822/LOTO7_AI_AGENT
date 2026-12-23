"""Tests for common-date sensitivity. All future data in tests are synthetic."""
from collections import Counter
from copy import deepcopy
from math import comb
import random

import pytest

from research import block_offset_replay as s
from research import block_offset_forward as f


Q = "c3s2"
HOLD, GAIN = s.prior.candidates(Q)[:2]


def row(n, v=0):
    return dict(draw=n, date=str(n), any_prize=v, winning_tickets=v, ticket_grades="mock", main_ge4=v, main_ge5=v, main_ge6=0,
                reference_yen=100*v, tickets="offer" if v else "base", selected="mock")


def history():
    names = ["current", *(k for q in s.RATIOS for k in s.prior.candidates(q))]
    return [{name:row(n) for name in names} for n in range(229,709)]


def test_frozen_protocol(tmp_path,monkeypatch):
    spec = s.protocol()
    assert spec["version"] == s.VERSION and spec["common"] == [468,708]
    assert spec["block"] == s.BLOCK and spec["parts"] == [[468,587],[588,708]]
    assert tuple(spec["ratios"]) == s.RATIOS and tuple(spec["metrics"]) == s.METRICS
    assert tuple(spec["references"]) == s.REFS and tuple(spec["rules"]) == s.RULES
    assert s.TESTS == 5760 and not spec["production_promotion"]
    bad = tmp_path/"bad"
    bad.write_text("{}")
    monkeypatch.setattr(s,"SPEC",bad)
    with pytest.raises(ValueError,match="drift"):
        s.protocol()


def test_all_120_calendars_cover_exact_common_draws():
    starts = set()
    for j in range(120):
        grid = list(range(349+j,709,120))
        count = Counter()
        for n in range(468,709):
            k = s.anchor(j,n)
            assert k == max(x for x in grid if x<=n)
            assert 229<=k-120<k<=n<k+120
            count[k]+=1
        assert list(count.values()) == [1+j,120,120-j]
        starts.update(count)
    assert starts == set(range(349,709))
    assert [s.anchor(j,709) for j in range(120)] == [709,*range(590,709)]


@pytest.mark.parametrize("offset,n", [(-1,468),(120,468),(False,469),(1.,468),(0,467),(119,710),(0,468.)])
def test_no_invalid_calendar(offset,n):
    with pytest.raises(ValueError):
        s.anchor(offset,n)


@pytest.mark.parametrize("start",[349,350,468,469,542,589,708,709])
def test_compare_every_omission_to_a_fresh_recount(start):
    rng = random.Random(start)
    names = s.prior.candidates(Q)
    train = [{a:row(n,int(rng.random()<.18)) for a in names} for n in range(start-120,start)]
    result = s.choose(train,Q,start)
    def winner(block):
        def key(a):
            return (*(sum(x[a][k] for x in block) for k in ("main_ge5","main_ge4","any_prize")),
                    sum(x[a]["tickets"] == x[HOLD]["tickets"] for x in block))
        return max(names,key=key)
    assert result["auto"] == winner(train)
    assert [r["winner"] for r in result["omissions"]] == [winner(train[:i]+train[i+1:]) for i in range(120)]
    assert result["robust"] == (HOLD if result["influential"] else result["auto"])
    if start in (349,469,589,709):
        assert result == s.prior.choose(train,Q,start)


@pytest.mark.parametrize("size,start", [(119,349),(121,349),(120,350),(120,348),(120,710),(120,349.)])
def test_reject_incomplete_or_misaligned_training(size,start):
    with pytest.raises(ValueError):
        s.choose(history()[:size],Q,start)


def test_training_before_target_only_and_reuse():
    h = history()
    for n in (348,349):
        h[n-229][GAIN] = row(n,1)
    plans = s.plans_for(h,[349,350])
    assert plans[349,Q]["influential"] == [348] and plans[349,Q]["robust"] == HOLD
    assert plans[350,Q]["influential"] == [] and plans[350,Q]["robust"] == GAIN
    h[350-229][HOLD] = row(350,1)
    for r in h:
        r[HOLD]["reference_yen"] = 10**7
    assert plans == s.plans_for(h,[349,350])
    for n in range(350,470):
        assert s.applied(plans[350,Q],"auto",n) == GAIN
    for n in (349,470):
        with pytest.raises(ValueError):
            s.applied(plans[350,Q],"auto",n)
    with pytest.raises(ValueError):
        s.plans_for(h[1:],[349])
    with pytest.raises(ValueError):
        s.applied(dict(plans[350,Q],train_end=350),"auto",350)


def test_zero_rejects_an_unrelated_snapshot():
    h = history()
    with pytest.raises(ValueError,match="reproduce"):
        s.verify_zero(h, s.plans_for(h,[349,469,589]))


@pytest.mark.parametrize("g,l", [(0,0),(1,1),(1,0),(4,12),(20,0),(120,121)])
def test_paired_counts_and_correction(g,l):
    left = [row(n,int(i<g)) for i,n in enumerate(s.DRAWS)]
    right = [row(n,int(g<=i<g+l)) for i,n in enumerate(s.DRAWS)]
    v = s.paired(left,right,"main_ge5")
    assert v["first"]+v["last"] == v["delta"] == g-l
    assert v["gained"] == g and v["lost"] == l and v["without_best"] == g-l-int(g>0)
    k = g+l
    p = sum(comb(k,i) for i in range(k+1) if abs(2*i-k)>=abs(g-l))/2**k
    assert v["paired_p"] == p and v["adjusted"] == min(1.,5760*p)
    money = s.paired(left,right,s.CASH)
    assert money["delta"] == (g-l)*100 and money["paired_p"] is money["adjusted"] is None


def test_money_and_part_boundaries():
    left = [row(n) for n in s.DRAWS]
    right = deepcopy(left)
    left[119][s.CASH] = 9100
    right[120][s.CASH] = 1500
    diff = s.paired(left,right,s.CASH)
    assert (diff["first"],diff["last"],diff["without_best"]) == (9100,-1500,-1500)
    assert diff["gain_draws"] == "587" and diff["loss_draws"] == "588"
    for key,v in [(s.CASH,None),("main_ge5",2),("draw",100),("date","invalid")]:
        bad = deepcopy(left)
        bad[10][key] = v
        with pytest.raises(ValueError):
            s.paired(bad,right,key if key in s.METRICS else s.CASH)
    with pytest.raises(ValueError):
        s.paired(left[1:],right,s.CASH)


def test_distribution_requires_consistent_reference_and_grid():
    v = [dict(offset=i, reference=65, delta=i-59, first=i-59, last=0, without_best=i-60) for i in range(120)]
    x = s.distribution(v)
    assert x["median"] == .5 and (x["positive"],x["tied"],x["negative"]) == (60,1,59)
    assert x["positive_without_best"] == 59 and x["both_positive"] == 0
    for bad in (v[:-1],v[::-1],v[:-1]+[dict(v[-1],reference=42)]):
        with pytest.raises(ValueError):
            s.distribution(bad)


def test_forward_bindings_are_method_specific_and_zero_matches():
    h = history()
    for n in (708,707):
        h[n-229][GAIN] = row(n,1)
    p = s.prior.lock(h[-120:])
    parent = dict(target=709,methods={a:p[a.split("_")[1]][a.split("_")[0]] for a in s.ARMS},
                  earlier=dict(hashes={a:f.prior.digest(a) for a in s.prior.previous.ARMS}))
    scheduled = f.choices(h,parent)
    assert len({x["binding"] for x in scheduled}) == len(scheduled) == 480
    assert scheduled[0]["method"] == GAIN and scheduled[4]["method"] == HOLD
    assert all(x["start"]<=709<x["start"]+120 for x in scheduled)
    parent["methods"]["auto_c3s2"] = HOLD
    with pytest.raises(ValueError, match="zero"):
        f.choices(h,parent)
    with pytest.raises(ValueError, match="mismatch"):
        f.check_parent(parent,h)


@pytest.fixture
def linked(monkeypatch):
    monkeypatch.setattr(s.prior,"history_check",lambda rows:None)
    monkeypatch.setattr(f,"check_parent",lambda parent,history:None)
    monkeypatch.setattr(f,"choices",lambda h,p:[dict(offset=0,arm="auto_c3s2",method=GAIN)])
    rows = [{} for _ in range(708)]
    parent = dict(scheduled="2026-12-25",recorded_at_jst="2026-12-23T21:00:00+09:00",
                  prefix_digest=f.prior.digest(rows),earlier={})
    reg = dict(**f.protocol(),scheduled=parent["scheduled"],recorded_at_jst="2026-12-23T22:00:00+09:00",
               choices=f.choices([],parent),earlier=parent)
    return reg,rows


@pytest.mark.parametrize("key,bad", [("target",710),("choices",[]),("issued",True),("code",{}),
    ("production_promotion",True),("parent_sha256",""),("scheduled","2026-12-26"),
    ("recorded_at_jst","2026-12-25T17:00:00+09:00"),("recorded_at_jst","2026-12-23T20:59:00+09:00")])
def test_invalid_forward_blocked(linked,key,bad):
    reg,rows = linked
    with pytest.raises(ValueError):
        f.grade(dict(reg,**{key:bad}),rows,[],[])


def test_future_requires_verified_outcome_and_issuance(linked,monkeypatch):
    reg,rows = linked
    def verified(earlier,history,issued):
        if len(history)<709:
            return dict(status="WAIT_FOR_RESULT",scored=False)
        if not issued:
            raise ValueError("ledger")
        return dict(scored=True,results={GAIN:row(709,1)})
    monkeypatch.setattr(f.previous.previous,"grade",verified)
    assert f.grade(reg,rows,[],[])["scored"] == 0
    rows.append({"回別":"第709回","抽せん日":"2026-12-25"})
    with pytest.raises(ValueError,match="ledger"):
        f.grade(reg,rows,[],[])
    assert f.grade(reg,rows,[True],[])["results"][0]["main_ge5"] == 1
    rows[-1]["回別"]="第710回"
    with pytest.raises(ValueError,match="result"):
        f.grade(reg,rows,[True],[])
