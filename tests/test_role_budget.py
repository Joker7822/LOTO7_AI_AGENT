from copy import deepcopy
from datetime import datetime,timedelta
from itertools import product
from pathlib import Path
import json

import numpy as np
import pytest

from audit_ledger import read_csv, fmt
from research import role_budget as model
from research import role_budget_forward as future


@pytest.fixture(scope="module")
def history():
    return read_csv(Path("loto7.csv"))[:129]


@pytest.fixture(scope="module")
def data(history):
    return model.replay(history[:127])


def test_assignment_counts_and_tied_scores():
    assert len(model.SPLITS)==21 and sum(map(len,model.SPLITS.values()))==243
    assert len(model.MATCHES)==26
    assert sum(49**len(m) for m in model.MATCHES)==36506
    np.testing.assert_array_equal(model.doubled_rank([5,2,3,3,3]),[8,0,4,4,4])
    for code,(roles,edits,value) in model.solve(np.zeros((985,3),dtype=int)).items():
        assert "r"+"".join(str(roles.count(c)) for c in "WMH")==code
        assert edits==[] and value==0
    with pytest.raises(ValueError):
        model.solve(np.zeros((980,3)))


def test_independent_all_layouts_for_all_assignments():
    # Enumerate all layouts explicitly, without factoring each pair's objective.
    values=np.random.default_rng(602).integers(0,1100,size=(985,3))
    all_ids=[]
    for links in model.MATCHES:
        for options in product(range(49),repeat=len(links)):
            ids=list(range(5))
            for edge,k in zip(links,options,strict=True):
                i,j=model.EDGES[edge]
                ids[i]=5+49*edge+k
                ids[j]=495+49*edge+k
            all_ids.append(ids)
    array=np.asarray(all_ids)
    assert array.shape==(36506,5)
    maximum={name:0 for name in model.SPLITS}
    for roles in product(range(3),repeat=5):
        key="r"+"".join(str(roles.count(k)) for k in range(3))
        score=values[array,np.asarray(roles)].sum(axis=1)
        maximum[key]=max(maximum[key],int(score.max()))
    for name,(labels,moves,score) in model.solve(values).items():
        slots=[i for a,_,b,_ in moves for i in (a,b)]
        assert len(set(slots))==len(slots)
        assert score==maximum[name]


def test_evidence_is_grade_specific():
    seats=[tuple(range(i,i+7)) for i in range(1,36,7)]
    main=np.zeros((104,37),dtype=np.int8)
    extra=np.zeros_like(main)
    main[:52,:6]=1
    main[:52,36]=1
    main[52:,7:11]=1
    main[52:,14:17]=1
    extra[:52,20:22]=1
    extra[52:,17:19]=1
    scores,n=model.evidence(seats,main,extra)
    assert n>0 and scores[0,2]>scores[1,2]==scores[2,2]
    assert scores[1,1]>scores[0,1]==scores[2,1]
    assert scores[0,0]==scores[1,0]==scores[2,0]
    with pytest.raises(ValueError,match="104"):
        model.evidence(seats,main[1:],extra[1:])


def test_selection_uses_last_104_and_both_halves():
    flat={name:(0,0,0) for name in ["fixed",*model.SPLITS]}
    assert model.select([flat]*104)==model.DEFAULT
    good=dict(flat,r500=(1,0,0),r005=(1,0,0))
    tail=[good]*52+[dict(flat,r500=(1,0,0))]+[flat]*51
    assert model.select(tail[:-1])==model.DEFAULT
    assert model.select(tail)=="r500"
    assert model.select(tail+[flat]*104)==model.DEFAULT
    assert model.select([dict(flat,r302=(1,0,0),r104=(1,1,0))]*104)=="r104"
    assert model.select([dict(flat,r302=(1,0,1),r104=(1,0,0))]*104)=="r302"


def test_future_does_not_change_layout(history,data):
    altered=deepcopy(history)
    for i in range(124,129):
        for field in ("本数字","ボーナス数字","4等当選金額","5等当選金額","6等当選金額"):
            altered[i][field]=history[i-124][field]
    n=len(model.ARMS)
    for a,b in zip(data[:n],model.replay(altered)[:n],strict=True):
        for key in ("arm","roles","split","tickets","path","training_score","high_ticket_count"):
            assert a[key]==b[key]
    with pytest.raises(ValueError):
        model.replay(history[:124])


def test_audit_order_missing_and_tampered(data,tmp_path):
    result=model.save(data,"fixture",tmp_path/"output")
    assert result["historical_only"] and result["future_observations"]==0
    assert not result["production_promotion"]
    assert len(data)==75
    with pytest.raises(FileExistsError):
        model.save(data,"fixture",tmp_path/"output")
    with pytest.raises(ValueError):
        model.check_sequence(data[1:])
    with pytest.raises(ValueError):
        model.check_sequence([data[1],data[0],*data[2:]])
    with pytest.raises(ValueError,match="adaptive"):
        model.check_sequence([*data[:-1],dict(data[-1],split="r500")])
    with pytest.raises(ValueError,match="misaligned"):
        model.check_sequence([data[0],dict(data[1],excluded_pair="x"),*data[2:]])


def test_aligned_cash_and_high_prize_sensitivity(data):
    a=[dict(r,draw=610+i,reference_yen=amount) for i,(r,amount) in
       enumerate(zip(data[::25],[300,25000,600],strict=True))]
    b=[dict(r,reference_yen=500) for r in a]
    stats=model.paired(a,b)
    assert stats["excluding_611_yen"]==900
    assert stats["min_delta_excluding_one"]==-100
    assert stats["max_delta_excluding_one"]==24600


def test_pending_duplicate_future_and_synthetic_scoring(history,data,monkeypatch):
    prev,prior=future.previous,future.prior
    for mod in (model,model.prior,prior):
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
    _,proof=future.selections(prefix,mix)
    record=dict(**future.protocol(),**proof,earlier=mix,target=126,scheduled=actual["抽せん日"],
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
    for r in data[25:50]:
        for k in (*model.METRICS,"reference_yen","capped_yen"):
            assert done["totals"][r["arm"]][k]==r[k]
    with pytest.raises(ValueError,match="duplicate"):
        future.progress([record,record],prefix,[])
    for k,v in (("selected","r005"),("hashes",{}),("code",{}),("issued",True),
                ("earlier_digest",""),("recorded_at_jst",day.replace(hour=17).isoformat())):
        with pytest.raises(ValueError):
            future.grade(dict(record,**{k:v}),prefix,[])
