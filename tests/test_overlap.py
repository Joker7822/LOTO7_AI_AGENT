from collections import Counter
from copy import deepcopy
from datetime import datetime,timedelta
from math import comb
from pathlib import Path
import json

import pytest
from audit_ledger import read_csv,fmt
from research import overlap_exact as exact
from research import overlap_replay as model
from research import overlap_forward as future


@pytest.fixture(scope="module")
def history():
    return read_csv(Path("loto7.csv"))[:129]


@pytest.fixture(scope="module")
def data(history):
    return model.replay(history[:127])


@pytest.fixture(scope="module")
def shapes():
    return exact.scan()


def test_exact_fair_disjoint_and_first_prize(shapes):
    fixed=exact.exact(())
    assert fixed["any_prize"]==849738300 and fixed["multi"]==7203000
    assert fixed["three_plus"]==0
    assert exact.TOTAL==4478530320
    for k in (4,5,6):
        events=sum(comb(7,h)*comb(30,7-h) for h in range(k,8))
        assert fixed[f"main_ge{k}"]==5*events*comb(30,2)
    assert all(r["jackpot"]==2175 for r in shapes)
    assert all(r["any_prize"]<=fixed["any_prize"] for r in shapes)


def test_complete_search_and_winners(shapes):
    assert len(shapes)==1062
    assert sum(r["orbit"] for r in shapes)==76764
    opt=exact.optima(shapes)
    for n in range(28,35):
        value=opt[str(n)]["max_any"]
        assert value["pattern"]==model.PATTERNS["any"+str(n)]
        assert value["any_prize"]<opt[str(n+1)]["max_any"]["any_prize"]
    for n in ("28","32"):
        assert opt[n]["max_multi"]["pattern"]==model.PATTERNS["multi"+n]


def test_symmetry_distinctness_and_expected_number(shapes):
    assert exact.exact((3,5,6))==exact.exact((24,20,12))
    assert exact.exact((3,3,3))["multi"]>exact.exact((3,5,6))["multi"]
    no_bonus=comb(26,2)
    wins3=comb(7,3)*comb(30,4)*(comb(30,2)-no_bonus)
    wins4=sum(comb(7,h)*comb(30,7-h) for h in range(4,8))*comb(30,2)
    for r in shapes:
        assert sum(k*r[f"won_{k}"] for k in range(1,6))==5*(wins3+wins4)
        assert sum(r[f"best_{i}"] for i in range(1,7))==r["any_prize"]
    for pattern in ((3,)*7,(3,)*8,(32,),(1,),(0,)):
        with pytest.raises(ValueError):
            exact.exact(pattern)


def test_placement_keeps_top_labels_and_multiplicity():
    base=[tuple(range(i,i+7)) for i in range(1,36,7)]
    order=list(range(35,0,-1))
    for name,p in model.PATTERNS.items():
        seats=model.place(base,order,p)
        assert set().union(*seats)==set(order[:exact.union_size(p)])
        counts=Counter(n for t in seats for n in t)
        assert [counts[x] for x in order[:len(p)]]==sorted([m.bit_count() for m in p],reverse=True)
        assert len(set(seats))==5
        if not p:
            assert seats==base
    with pytest.raises(ValueError):
        model.place(base,order[:-1],(3,))
    with pytest.raises(ValueError):
        model.validate(base[:4]+[base[0]])


def test_two_concurrent_winners_and_unavailable_amount(history):
    group=[(1,2,3,4,5,6,7),(1,2,3,4,5,6,8),tuple(range(9,16)),tuple(range(16,23)),tuple(range(23,30))]
    target=dict(history[0],本数字="01 02 03 04 05 06 07",ボーナス数字="08 11",
                **{"1等当選金額":"500,000円","2等当選金額":"50,000円"})
    value=model.grade(group,target)
    assert value["winning_tickets"]==2 and value["any_prize"]==1 and value["multi"]==1
    assert value["reference_yen"]==550000 and value["capped_yen"]==10000
    missing=model.grade(group,dict(target,**{"1等当選金額":""}))
    assert missing["reference_yen"] is None and missing["winning_tickets"]==2


def test_no_target_or_future_data(history,data):
    altered=deepcopy(history)
    for i in range(124,129):
        for k in ("本数字","ボーナス数字","4等当選金額","5等当選金額","6等当選金額"):
            altered[i][k]=history[i-124][k]
    n=len(model.ARMS)
    for a,b in zip(data[:n],model.replay(altered)[:n],strict=True):
        assert all(a[k]==b[k] for k in ("arm","ranking","mask","coverage","tickets"))
    with pytest.raises(ValueError):
        model.replay(history[:124])


def test_integrity_and_output(data,tmp_path):
    results=model.save(data,"sample",tmp_path/"runs")
    assert not results["production_promotion"] and results["future_observations"]==0
    assert results["sections"]["all"]["n"]==3
    with pytest.raises(FileExistsError):
        model.save(data,"sample",tmp_path/"runs")
    with pytest.raises(ValueError):
        model.summarize(data[1:])
    with pytest.raises(ValueError):
        model.summarize([dict(data[0],coverage=32),*data[1:]])
    with pytest.raises(ValueError):
        model.summarize([data[1],data[0],*data[2:]])
    sample=model.summarize([dict(data[0],reference_yen=None),*data[1:]])
    assert sample["totals"]["fixed"]["reference_yen"] is None
    assert sample["totals"]["any32"]["delta_yen"] is None


def test_pending_duplicate_future_and_synthetic_scoring(history,data,monkeypatch):
    budget,prev,prior=future.previous,future.previous.previous,future.prior
    for mod in (model,model.previous,budget.model,prior):
        monkeypatch.setattr(mod,"FIRST",126)
    prefix=history[:125]
    actual=history[125]
    day=datetime.fromisoformat(actual["抽せん日"]).replace(tzinfo=prior.JST)
    arms,initial=prior.compute(prefix)
    first=dict(target=126,first=126,last=734,version=prior.study.VERSION,primary=prior.study.PRIMARY,
               issued=False,research_only=True,promotion=False,prefix_sha256=prior.digest(prefix),
               source_sha256="fixture",hashes=initial,scheduled=actual["抽せん日"],
               recorded_at_jst=(day-timedelta(days=3)).isoformat(),code_sha256=prior.code_identity())
    upper=prev.previous
    _,proof=upper.commitment(prefix,first)
    second=dict(version=upper.current.VERSION,target=126,primary=upper.current.PRIMARY,earlier=first,
                code=upper.identity(),recorded_at_jst=(day-timedelta(days=2)).isoformat(),
                research_only=True,production_promotion=False,issued=False,**proof)
    _,hashes=prev.selections(prefix,second)
    mix=dict(**prev.protocol(),earlier=second,target=126,scheduled=actual["抽せん日"],
             recorded_at_jst=(day-timedelta(days=1)).isoformat(),hashes=hashes)
    _,old_proof=budget.selections(prefix,mix)
    budget_record=dict(**budget.protocol(),**old_proof,earlier=mix,target=126,scheduled=actual["抽せん日"],
                       recorded_at_jst=(day-timedelta(hours=1)).isoformat())
    _,proof=future.selections(prefix,budget_record)
    record=dict(**future.protocol(),**proof,earlier=budget_record,target=126,scheduled=actual["抽せん日"],
                recorded_at_jst=day.isoformat())
    pending=future.progress([record],prefix,[])
    assert pending["pending"]==[126] and pending["totals"] is None
    with pytest.raises(ValueError,match="baseline"):
        future.grade(record,history,[])
    issued=[dict(target_round="第126回",ticket=str(i),predicted_numbers=fmt(t),
                 model_version="rank+pair-ridge-fixed-v1+v4",data_sha256="fixture",
                 prediction_created_at_jst=day.replace(hour=14).isoformat())
            for i,t in enumerate(arms["fixed"][0],1)]
    done=future.progress([json.loads(json.dumps(record))],history[:127],issued)
    assert done["scored"]==1 and done["missed"]==[127] and not done["complete"]
    for r in data[len(model.ARMS):2*len(model.ARMS)]:
        for k in (*model.FIELDS,"reference_yen","capped_yen"):
            assert done["totals"][r["arm"]][k]==r[k]
    with pytest.raises(ValueError,match="duplicate"):
        future.progress([record,record],prefix,[])
    for k,v in (("hashes",{}),("code",{}),("issued",True),
                ("earlier_digest",""),("recorded_at_jst",day.replace(hour=17).isoformat())):
        with pytest.raises(ValueError):
            future.grade(dict(record,**{k:v}),prefix,[])
