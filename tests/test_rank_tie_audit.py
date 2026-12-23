from copy import deepcopy
from datetime import datetime,timedelta
from math import comb
from pathlib import Path
import json

import numpy as np
import pytest

from audit_ledger import read_csv,fmt
from research import rank_tie_audit as model
from research import rank_tie_forward as future


@pytest.fixture(scope="module")
def history():
    return read_csv(Path("loto7.csv"))[:129]


@pytest.fixture(scope="module")
def data(history):
    return model.replay(history[:127],check=True)


def test_alignment_with_production_and_distinct_number_pool(history,data):
    assert len(data["numbers"])==111 and len(data["orders"])==114 and len(data["blocks"])==96
    assert len(data["tickets"])==18
    for j in range(125,128):
        order,trace,layouts = model.forecast(history[:j-1])
        assert trace["final_mask"]==data["trace"][j-125]["final_mask"]
        assert all(sorted(a)==list(range(1,38)) for a in order.values())
        seen = set()
        for row in [r for r in data["tickets"] if r["draw"]==j]:
            seen.add(row["excluded_pair"])
            assert row["tickets"]==model.source_study.pack(layouts[row["arm"]][0])
        assert len(seen)==1


def test_no_outcome_leakage(history,data):
    altered = deepcopy(history)
    for i in range(124,129):
        for k in ("本数字","ボーナス数字","4等当選金額","5等当選金額","6等当選金額"):
            altered[i][k] = history[i-124][k]
    other = model.replay(altered)
    assert data["trace"][0]==other["trace"][0]
    for field,k in (("orders","order"),("tickets","tickets"),("numbers","learned"),("blocks","recent")):
        assert [r[k] for r in data[field] if r["draw"]==125]==[
            r[k] for r in other[field] if r["draw"]==125]
    with pytest.raises(ValueError):
        model.replay(history[:124])


def test_selector_filters_and_payout_fallback(history,monkeypatch):
    x = model.training_arrays_from_canonical_rows(history)[0][:124]
    blocks = np.zeros((32,3))
    p = model.subset.probabilities(x)
    def choose():
        return model.plan(history[:124],p,blocks,np.arange(37),False)[1]
    assert choose()["reason"]=="no_eligible"
    blocks[1,:] = .01
    assert choose()["reason"]=="hot20_only"
    blocks[2,:] = [.01,.01,-.001]
    assert choose()["relaxed"]==2 and choose()["final_mask"]==0
    blocks[2,2] = .01
    assert choose()["reason"]=="selected" and choose()["final_mask"]==2
    monkeypatch.setattr(model.subset,"unawarded_matches",lambda *_:[dict(draw="test")])
    assert choose()["reason"]=="unawarded_first" and choose()["all_equal"]==1


def test_tie_policy_and_partial_credit():
    neutral = [3,2,1,4]
    order = model.rerank(np.array([1,1,0,0]),np.array([0.,1.,9.,9.]),neutral)
    assert order==[2,1,3,4]
    y = np.array([1]*7+[0]*30)
    stats = model.score_only(np.ones(37),y)
    assert stats["midrank_sum"]==133 and stats["fractional_top7"]==pytest.approx(49/37)
    strict = model.score_only(-np.arange(37),y)
    assert strict==dict(midrank_sum=28,fractional_top7=7)
    with pytest.raises(ValueError):
        model.rank_stats([1]*37,y)


def test_guard_requires_both_halves():
    assert not model.confirmed([(1,1)]*103)
    assert not model.confirmed([(0,0)]*52+[(2,1)]*52)
    assert not model.confirmed([(2,1)]*52+[(1,-1)]*52)
    assert model.confirmed([(-1,-1)]+[(1,0)]*104)


def test_rank_null_against_closed_form():
    for n in (1,2,5):
        lo,cdf = model.rank_null(n)
        assert lo==28*n and len(cdf)==210*n+1
        assert cdf[0]==pytest.approx(comb(37,7)**(-n),abs=1.e-15)
        assert cdf[-1]==pytest.approx(1.)
        assert np.diff(cdf).min()>=0
        assert np.max(np.abs(cdf[:-1]+cdf[-2::-1]-1))<1.e-12


def test_summary_and_rejections(data,tmp_path):
    s = model.save(data,"fixture",tmp_path/"results")
    assert s["sections"]["all"]["n"]==3
    assert s["sections"]["all"]["ranks"]["current"]["rank_gain"]==0
    assert s["sections"]["all"]["ranks"]["m00"]["midrank"]==19
    assert s["sections"]["all"]["tickets"]["current"]["gained"]==0
    assert s["sections"]["all"]["tickets"]["current"]["changed"]==0
    with pytest.raises(FileExistsError):
        model.save(data,"fixture",tmp_path/"results")
    for field in data:
        with pytest.raises(ValueError):
            model.summarize(dict(data,**{field:data[field][1:]}),"fixture")
    broken = deepcopy(data)
    broken["tickets"][1]["excluded_pair"]="00 00"
    with pytest.raises(ValueError,match="pool"):
        model.summarize(broken,"fixture")
    example = dict(data["tickets"][0],reference_yen=None)
    assert model.ticket_totals([example],[example])["reference_yen"] is None


def test_future_chain_and_official_match(history,data,monkeypatch):
    overlap = future.previous
    budget,prev,prior = overlap.previous,overlap.previous.previous,overlap.prior
    for mod in (model,overlap.model,overlap.model.previous,budget.model,prior):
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
    _,_,proof = future.selections(prefix,earlier)
    record = dict(**future.protocol(),**proof,earlier=earlier,target=126,scheduled=actual["抽せん日"],
                  recorded_at_jst=day.isoformat())
    pending = future.progress([record],prefix,[])
    assert pending["pending"]==[126] and pending["totals"] is None
    with pytest.raises(ValueError,match="baseline"):
        future.grade(record,history,[])
    issued = [dict(target_round="第126回",ticket=str(i),predicted_numbers=fmt(t),
                   model_version="rank+pair-ridge-fixed-v1+v4",data_sha256="fixture",
                   prediction_created_at_jst=day.replace(hour=14).isoformat())
              for i,t in enumerate(arms["fixed"][0],1)]
    done = future.progress([json.loads(json.dumps(record))],history[:127],issued)
    assert done["scored"]==1 and done["missed"]==[127] and not done["complete"]
    for group in ("orders","tickets"):
        for r in [r for r in data[group] if r["draw"]==126]:
            if group=="orders":
                assert done["totals"]["ranks"][r["arm"]]["mean_rank"]==r["rank_sum"]/7
            else:
                for k in ("any_prize","main_ge4","retry","reference_yen"):
                    assert done["totals"]["tickets"][r["arm"]][k]==r[k]
    with pytest.raises(ValueError,match="duplicate"):
        future.progress([record,record],prefix,[])
    for k,v in (("ticket_hashes",{}),("rank_hashes",{}),("code",{}),("issued",True),
                ("earlier_digest",""),("prefix_digest",""),("recorded_at_jst",day.replace(hour=17).isoformat())):
        with pytest.raises(ValueError):
            future.grade(dict(record,**{k:v}),prefix,[])
