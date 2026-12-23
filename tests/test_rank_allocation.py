from copy import deepcopy
from datetime import datetime,timedelta
from math import comb
from pathlib import Path
import json

import numpy as np
import pytest

from audit_ledger import read_csv,fmt
from research import overlap_exact as exact
from research import rank_allocation as model
from research import rank_allocation_forward as future


@pytest.fixture(scope="module")
def history():
    return read_csv(Path("loto7.csv"))[:129]


@pytest.fixture(scope="module")
def data(history):
    return model.replay(history[:128],check=True)


def test_factorial_shape_pool_and_ranked_anchor(history,data):
    assert len(data)==4*36 and len(set(model.ARMS))==36
    assert len(model.SWAPS)==490
    for draw in range(125,129):
        group = {r["arm"]:r for r in data if r["draw"]==draw}
        for r in group.values():
            pool = set(range(1,38))-set(map(int,r["excluded_pair"].split()))
            tickets = [tuple(map(int,t.split())) for t in r["tickets"].split("|")]
            model.validate_portfolio(tickets)
            assert set().union(*tickets)==pool and len(pool)==35
            labels = set(map(int,r["retained"].split()))
            if r["layout"]=="spread":
                assert sorted(len(set(t)&labels) for t in tickets)==[1,1,1,2,2]
            elif r["layout"]!="v4":
                assert labels==set(tickets[r["locked"]-1])
            if r["policy"]!="fixed":
                assert r["top"]==r["retained"]
            if r["layout"] in ("four","five"):
                start = group[r["rank"]+"_"+r["policy"]+"_anchor"]
                assert r["locked"]==start["locked"] and bool(r["exchange"])==(r["tickets"]!=start["tickets"])
    orders,plans = model.forecast(history[:124])
    for r in data[:36]:
        assert model.previous.source_study.pack(plans[r["arm"]]["tickets"])==r["tickets"]


def test_no_target_or_future_leakage(history,data):
    modified = deepcopy(history)
    for i in range(124,129):
        for k in ("本数字","ボーナス数字","4等当選金額","5等当選金額","6等当選金額"):
            modified[i][k] = history[i-124][k]
    trial = model.replay(modified)
    for x,y in zip(data[:36],trial[:36],strict=True):
        assert all(x[k]==y[k] for k in ("arm","top","retained","tickets","excluded_pair","exchange","mask"))
    with pytest.raises(ValueError):
        model.replay(history[:124])


def test_minimal_swaps_preserve_unrelated_seats():
    base = [tuple(range(i,i+7)) for i in range(1,36,7)]
    top = [1,2,8,9,10,15,22]
    order = top+[i for i in range(1,36) if i not in top]
    new,locked,swaps = model.anchor(base,order)
    assert locked==1 and swaps==4 and set(new[1])==set(top)
    assert sum(len(set(x)-set(y)) for x,y in zip(base,new))==2*swaps
    assert model.anchor(new,order)==(new,1,0)
    with pytest.raises(ValueError):
        model.anchor(base,order[:-1])


def test_restricted_pair_uses_highest_allowed_score():
    scores = np.zeros(666)
    ids = list(zip(model.ridge.LEFT+1,model.ridge.RIGHT+1))
    for pair,value in [((1,2),3),((4,18),2),((8,11),1)]:
        scores[ids.index(pair)] = value
    order = list(range(1,38))
    assert model.protected_pair(scores,np.arange(666),order,(1,2))==(8,11)
    assert model.protected_pair(scores,np.arange(666),order,(8,11))==(8,11)


def test_tier_swap_protection(history):
    main,bonus,_ = model.training_arrays_from_canonical_rows(history)
    base = [tuple(range(i,i+7)) for i in range(1,36,7)]
    def counts(tickets):
        x = np.array(tickets)-1
        h = main[-104:,x].sum(axis=2)
        z = bonus[-104:,x].sum(axis=2)
        return np.array([((h>=4)|((h==3)&(z>0))).any(axis=1),(h>=4).any(axis=1),
                         (h>=5).any(axis=1)]).reshape(3,2,52).sum(axis=2)
    before = counts(base)
    for locked in range(5):
        choices = model.improve(base,locked,main[-104:],bonus[-104:])
        for i,k in enumerate(("four","five"),1):
            tickets,exchange = choices[k]
            model.validate_portfolio(tickets)
            assert tickets[locked]==base[locked]
            diff = counts(tickets)-before
            assert (diff[[0,i]]>=0).all()
            assert bool(exchange)==(diff[i].sum()>0)
    with pytest.raises(ValueError):
        model.improve(base,1,main,bonus)


def test_same_draw_counts_sixth_prize_per_ticket(history):
    _,plans = model.forecast(history[:124])
    plan = plans[model.PRIMARY]
    a,b,c,d,e = plan["tickets"]
    actual = dict(history[124],本数字=fmt(a[:3]+b[:3]+c[:1]),ボーナス数字=fmt([a[3],b[3]]))
    record = model.score(model.PRIMARY,plan,actual)
    assert record["max3"]==record["max3_win"]==record["any_prize"]==1
    assert record["exact3_tickets"]==record["six_tickets"]==record["winning_tickets"]==2
    other = model.score(model.PRIMARY,plan,dict(actual,ボーナス数字=fmt(d[:2])))
    assert other["exact3_tickets"]==2 and other["max3_miss"]==1 and other["any_prize"]==0
    mixed = model.score(model.PRIMARY,plan,dict(actual,本数字=fmt(a[:4]+b[:3]),ボーナス数字=fmt([b[3],e[0]])))
    assert mixed["max3_win"]==0 and mixed["six_tickets"]==mixed["main_ge4"]==1
    assert mixed["winning_tickets"]==2 and mixed["any_prize"]==1


def test_exact_reference_and_missing_cash(data):
    fair = model.theory()
    full = exact.exact(())
    for k in (*model.METRICS,"jackpot"):
        assert fair[k]==pytest.approx(full[k]/exact.TOTAL,abs=1.e-14)
    assert fair["six_given_three"]==pytest.approx((4*26+comb(4,2))/comb(30,2))
    dummy = dict(data[0],reference_yen=None)
    assert model.totals([dummy],[dummy])["reference_yen"] is None


def test_replay_shape_guards_and_repeat_write(data,tmp_path):
    s = model.save(data,"sample",tmp_path/"results")
    assert s["comparisons"]==108 and s["production_promotion"] is False
    assert s["sections"]["all"]["totals"][model.REFERENCE]["changed"]==0
    with pytest.raises(FileExistsError):
        model.save(data,"sample",tmp_path/"results")
    for invalid in ([],data[1:],data[36:],[data[1],data[0],*data[2:]],
                    [dict(data[0],excluded_pair="00 00"),*data[1:]],
                    [dict(data[0],max3_win=9),*data[1:]]):
        with pytest.raises(ValueError):
            model.summarize(invalid,"sample")


def test_future_chain_and_official_match(history,data,monkeypatch):
    ranked = future.previous
    overlap = ranked.previous
    budget,prev,prior = overlap.previous,overlap.previous.previous,overlap.prior
    for mod in (model,ranked.model,overlap.model,overlap.model.previous,budget.model,prior):
        monkeypatch.setattr(mod,"FIRST",126)
    prefix,actual = history[:125],history[125]
    day = datetime.fromisoformat(actual["抽せん日"]).replace(tzinfo=prior.JST)
    arms,initial = prior.compute(prefix)
    first = dict(target=126,first=126,last=734,version=prior.study.VERSION,primary=prior.study.PRIMARY,
                 issued=False,research_only=True,promotion=False,prefix_sha256=prior.digest(prefix),
                 source_sha256="fixture",hashes=initial,scheduled=actual["抽せん日"],
                 recorded_at_jst=(day-timedelta(days=3)).isoformat(),code_sha256=prior.code_identity())
    upper = prev.previous
    _,proof = upper.commitment(prefix,first)
    second = dict(version=upper.current.VERSION,target=126,primary=upper.current.PRIMARY,earlier=first,
                  code=upper.identity(),recorded_at_jst=(day-timedelta(days=2)).isoformat(),
                  research_only=True,production_promotion=False,issued=False,**proof)
    _,hashes = prev.selections(prefix,second)
    mix = dict(**prev.protocol(),earlier=second,target=126,scheduled=actual["抽せん日"],
               recorded_at_jst=(day-timedelta(days=1)).isoformat(),hashes=hashes)
    _,proof = budget.selections(prefix,mix)
    previous = dict(**budget.protocol(),**proof,earlier=mix,target=126,scheduled=actual["抽せん日"],
                    recorded_at_jst=(day-timedelta(hours=1)).isoformat())
    _,proof = overlap.selections(prefix,previous)
    earlier = dict(**overlap.protocol(),**proof,earlier=previous,target=126,scheduled=actual["抽せん日"],
                   recorded_at_jst=day.isoformat())
    _,_,proof = ranked.selections(prefix,earlier)
    record = dict(**ranked.protocol(),**proof,earlier=earlier,target=126,scheduled=actual["抽せん日"],
                  recorded_at_jst=day.isoformat())
    _,proof = future.selections(prefix,record)
    latest = dict(**future.protocol(),**proof,earlier=record,target=126,scheduled=actual["抽せん日"],
                  recorded_at_jst=day.isoformat())
    wait = future.progress([latest],prefix,[])
    assert wait["pending"]==[126] and wait["totals"] is None
    with pytest.raises(ValueError,match="baseline"):
        future.grade(latest,history,[])
    issued = [dict(target_round="第126回",ticket=str(i),predicted_numbers=fmt(t),
                   model_version="rank+pair-ridge-fixed-v1+v4",data_sha256="fixture",
                   prediction_created_at_jst=day.replace(hour=14).isoformat())
              for i,t in enumerate(arms["fixed"][0],1)]
    done = future.progress([json.loads(json.dumps(latest))],history[:127],issued)
    assert done["scored"]==1 and done["missed"]==[127] and not done["complete"]
    for row in data[36:72]:
        for key in (*model.METRICS,"max3","six_tickets","reference_yen"):
            assert done["totals"][row["arm"]][key]==row[key]
    with pytest.raises(ValueError,match="duplicate"):
        future.progress([latest,latest],prefix,[])
    for k,v in (("hashes",{}),("code",{}),("issued",True),("primary","other"),
                ("earlier_digest",""),("prefix_digest",""),("recorded_at_jst",day.replace(hour=17).isoformat())):
        with pytest.raises(ValueError):
            future.grade(dict(latest,**{k:v}),prefix,[])
